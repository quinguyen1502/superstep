"""Run plans, event normalisation, human-response validation, and async write helpers."""
import asyncio, contextvars, functools, json, time
from dataclasses import dataclass
from typing import AsyncIterator, Callable, Iterator, Optional
from ..core.errors import CATALOG, AppError
from ..engine import repo_import
from ..engine.effects import Effects
from ..engine.errors import ValidationError
from ..engine.issues import Issue, issues_of
from ..engine.limits import cap_event
from ..engine.ports import Ports
from ..engine.runtime import arun_stream, run_stream
from ..models import Run

RESPONSE_MAX = 10_000  # characters of a human response
CANCEL_API = object()  # worker -> loop marker: the bus reported a cancel request
FENCED = object()      # worker -> loop marker: another worker claimed this run (stale lease)
RESUME_KEYS = ("node", "nodes", "state", "counts", "blob")  # what a progress checkpoint stores to continue from


@dataclass
class RunPlan:
    workflow_id: Optional[str]
    workflow: dict
    input: dict
    resolve: Optional[Callable[[str], dict]] = None  # credential lookup bound to the run's user
    # resuming a waiting run: same run id, earlier events, {node, value, state}
    run_id: Optional[str] = None
    previous: Optional[Run] = None
    resume: Optional[dict] = None
    source: str = "ui"  # ui | api | schedule | test
    version: Optional[int] = None  # stored workflow version that runs; None = unsaved edits
    trace_parent: Optional[dict] = None  # {trace_id, span_id} of the previous trace segment
    request_span: Optional[dict] = None  # {trace_id, span_id} of the HTTP request that queued the run (span link)
    recovered: bool = False       # continuing a queue job whose worker died
    checkpointing: bool = False   # save a progress checkpoint after each node (queue jobs)
    fence: Optional[int] = None   # lease generation of the queue job: every write carries it
    attempt: int = 1              # queue delivery attempt, sent to side effects as X-Studio-Attempt
    effects: Optional[Effects] = None  # idempotency keys / ledger / fencing guard, set by RunService._execute
    resumed_by: Optional[dict] = None  # {channel, user_id} when an approval channel answered
    ports: Optional[Ports] = None  # knowledge base / MCP services bound to the run's user
    invalid: Optional[list] = None  # subgraph reference errors found while planning, reported as WORKFLOW_INVALID
    steps: Optional[int] = None  # stop after this many working supersteps; None runs to the end
    until: Optional[str] = None  # pause after this node finishes; None runs to the end
    forked: Optional[dict] = None  # {run_id, checkpoint, nodes, edited}: a new run forked from a checkpoint of another one
    browser_lease: Optional[int] = None  # positive wire epoch = stored queue generation + 1; 1 covers an unclaimed UI run
    pending_wave: bool = False  # an answer of one wait in a wave was stored; the run stays waiting
    pending_event: Optional[dict] = None  # the next slot's run_waiting, so the panel stops showing the one just answered

    @property
    def imported(self) -> bool:
        return (self.workflow.get("source") or {}).get("kind") == "langgraph_import"

    def events(self) -> Iterator[dict]:
        if self.imported:
            return repo_import.run_imported(self.workflow, dict(self.input), resume=self.resume, checkpointing=self.checkpointing)
        if self.invalid:
            raise ValidationError(self.invalid)
        return run_stream(self.workflow, self.input, self.resolve, self.resume, self.effects, ports=self.ports, steps=self.steps, until=self.until)

    async def aevents(self) -> AsyncIterator[dict]:
        if self.invalid:
            raise ValidationError(self.invalid)
        async for ev in arun_stream(self.workflow, self.input, self.resolve, self.resume, self.effects, ports=self.ports, steps=self.steps, until=self.until):
            yield ev


DEFAULT_EVENTS = RunPlan.events


class RunLedger:
    """Ledger adapter for one run (engine.effects.Ledger): JSON in the node_results table, fenced writes."""

    def __init__(self, repo, rid: str, fence: Optional[int]):
        self.repo, self.rid, self.fence = repo, rid, fence

    def get(self, nid, it):
        row = self.repo.get(self.rid, nid, it)
        return json.loads(row.delta) if row else None

    def put(self, nid, it, delta, key):
        self.repo.put(self.rid, nid, it, dumps(delta), key, self.fence)


def dumps(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


def error_event(error: dict, **extra) -> dict:
    """WebSocket error event: structured `error` {code, message, details?} plus the legacy `errors` list, and the
    codes of validation messages in `issues`."""
    details = error.get("details")
    errors = details if isinstance(details, list) and details else [error["message"]]
    return {"type": "error", **extra, "error": error, "errors": errors,
            **({"issues": issues_of(errors)} if any(isinstance(e, Issue) for e in errors) else {})}


def normalise_event(ev: dict) -> dict:
    """Give engine/sandbox error events (which only carry `errors`) the structured `error` field."""
    if ev.get("type") != "error" or "error" in ev:
        return ev
    msgs = ev.get("errors") or [CATALOG["RUN_FAILED"][1]]
    code = ev.pop("code", None) or ("NODE_FAILED" if ev.get("node") else "RUN_FAILED")
    ev["error"] = {"code": code, "message": msgs[0], **({"details": msgs} if len(msgs) > 1 else {})}
    return ev


def human_response(response, *, allow_form: bool = False) -> str | dict:
    """Chat v1 opts into bounded JSON forms; other callers retain text/boolean semantics."""
    if isinstance(response, bool):
        response = "approved" if response else "rejected"
    if allow_form and isinstance(response, dict):
        try:
            encoded = json.dumps(response, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            encoded.encode("utf-8")  # reject malformed Unicode before persistence
            if len(encoded) > RESPONSE_MAX:
                raise ValueError("form too large")
            return json.loads(encoded)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise AppError("RUN_RESPONSE_INVALID", max=RESPONSE_MAX) from None
    if not isinstance(response, str) or len(response) > RESPONSE_MAX:
        raise AppError("RUN_RESPONSE_INVALID", max=RESPONSE_MAX)
    return response


def request_node(req: dict) -> Optional[str]:
    """The slot a studio answer names. Missing or blank means the caller did not say which question it showed."""
    node = req.get("node")
    return node if isinstance(node, str) and node else None


def approval_node(cp: dict, node: Optional[str]) -> Optional[str]:
    """Which approval this answer is for. One open approval can be unnamed. Several cannot."""
    approvals = [w.get("node") for w in cp.get("waits") or [] if isinstance(w, dict) and w.get("kind") == "approval" and w.get("node")]
    if node:
        if node not in approvals:
            raise AppError("RUN_NOT_WAITING")
        return node
    if len(approvals) > 1:
        raise AppError("RUN_NOT_WAITING")
    return approvals[0] if approvals else None


def follow_up_wait(cp: dict) -> Optional[dict]:
    """The run_waiting event for the next open slot, after one of a wave was stored. An approval comes before a child."""
    waits = [w for w in cp.get("waits") or [] if isinstance(w, dict)]
    w = next((x for x in waits if x.get("kind") == "approval"), None) or (waits[0] if waits else None)
    if not w:
        return None
    ev = {"type": "run_waiting", "node": w.get("node"), "prompt": w.get("prompt") or "", "ts": time.time()}
    for k in ("label", "tool", "arguments", "browser_intent"):
        if w.get(k) is not None:
            ev[k] = w[k]
    if w.get("kind") == "child" and w.get("run_id"):
        ev["wait"] = {"kind": "child", "run_id": w["run_id"]}
        if w.get("workflow_id") is not None:
            ev["workflow_id"] = w["workflow_id"]
    return cap_event(ev)


def code_runtime_of(events: list) -> Optional[str]:
    """Where this run's Code nodes ran: `subprocess` if any call ran unisolated, else `docker`, else None."""
    seen = {(e.get("code_output") or {}).get("runtime") for e in events if isinstance(e, dict) and isinstance(e.get("code_output"), dict)}
    return "subprocess" if "subprocess" in seen else ("docker" if "docker" in seen else None)


def parse_steps(req: dict) -> Optional[int]:
    """One-step runs send steps: 1. Omit the field to run until the end."""
    if "steps" not in req or req["steps"] is None:
        return None
    raw = req["steps"]
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
        raise AppError("RUN_REQUEST_INVALID")
    return raw


def parse_until(req: dict) -> Optional[str]:
    """Run-to-node sends until: the node id to pause after. Omit the field to ignore it."""
    if "until" not in req or req["until"] is None:
        return None
    raw = req["until"]
    if not isinstance(raw, str) or not raw:
        raise AppError("RUN_REQUEST_INVALID")
    return raw


def write_in_thread(fn, *args, **kwargs) -> asyncio.Future:
    """Run a write (run history, run bus entry) on a worker thread, submitted now and never cancelled."""
    call = functools.partial(contextvars.copy_context().run, fn, *args, **kwargs)
    return asyncio.shield(asyncio.get_running_loop().run_in_executor(None, call))
