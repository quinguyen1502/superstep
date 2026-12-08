"""Run history queries, serialization, checkpoint persistence, and terminal recording."""
import asyncio, json, time
from typing import Optional
from ..core.errors import AppError
from ..core.logging import get_logger
from ..engine import dataset_nodes
from ..engine.limits import cap_event, cap_run
from ..models import Run
from ..repositories import StaleLease
from ..repositories.run_usage import TERMINAL
from . import run_usage, time_travel
from .notification_hub import workflow_runs_channel
from .run_plan import RESUME_KEYS, code_runtime_of, dumps
from .telemetry import summarize, trace_url

log = get_logger("runs")


def readable_run(svc, rid, uid: str) -> Run:
    """A run of a saved workflow its owner (or the workflow's owner / an admin) may inspect."""
    r = svc.runs.get(rid) if isinstance(rid, str) else None
    if r is None or not r.workflow_id or r.workflow_id == "adhoc":
        raise AppError("RUN_NOT_FOUND")
    if r.owner != uid:
        row = svc.workflows.get(r.workflow_id)
        if row is None or svc.access is None or svc.access.access_of(row, uid) != "owner":
            raise AppError("RUN_NOT_FOUND")
    return r


def checkpoints(svc, rid: str, uid: str) -> dict:
    r = svc._readable_run(rid, uid)
    done = r.status not in ("running", "queued")
    return {"run_id": r.id, "workflow_id": r.workflow_id, "version": r.workflow_version, "status": r.status,
            "checkpoints": time_travel.checkpoints(json.loads(r.events or "[]"), json.loads(r.final_state or "null") if done else None)}


def watch_history(svc, wid: str, uid: str, rid: str | None = None) -> bool:
    """Same workflow/run visibility as history; shared viewers cannot learn of someone else's run."""
    row = svc._workflow(wid, uid)
    if rid is None:
        return True
    r = svc.runs.get(rid)
    everyone = svc.access is None or svc.access.access_of(row, uid) == "owner"
    return bool(r and r.workflow_id == wid and (everyone or r.owner == uid))


def history_changed(svc, wid: str | None, rid: str) -> None:
    hub = getattr(svc.notifier, "hub", None)
    if not hub or not wid or wid == "adhoc":
        return
    try:
        hub.publish(workflow_runs_channel(wid), {"type": "runs_changed", "run_id": rid})
    except Exception:
        log.warning("live history invalidation failed for run %s", rid)


def history(svc, wid: str, uid: str, tests: bool = False) -> list[dict]:
    """tests: the workflow's test runs instead of its other runs."""
    row = svc._workflow(wid, uid)
    everyone = svc.access is None or svc.access.access_of(row, uid) == "owner"  # owner and admins see every run
    rows = [r for r in svc.runs.list_for_workflow(wid, tests=tests) if everyone or r.owner == uid]
    chat = svc.chat().runs_info([r.id for r in rows if r.source == "chat"]) if svc.chat else {}  # who sent the message
    return [svc.row(r, uid, chat) for r in rows]


def run_links(svc, r: Run, uid: str) -> dict:
    """A workflow tool's child run names its parent; a parent waiting for a child names the child."""
    def ref(x: Optional[Run]) -> Optional[dict]:
        if x is None:
            return None
        seen = x.workflow_id and x.workflow_id != "adhoc" and (svc.access is None or svc.access.may(x.workflow_id, uid))
        w = svc.workflows.get(x.workflow_id) if seen else None
        return {"run_id": x.id, "workflow_id": x.workflow_id, "workflow_name": w.name if w else None, "status": x.status}
    out = {}
    if r.parent_run_id:
        out["parent"] = ref(svc.runs.get(r.parent_run_id))
    if r.status == "waiting" and r.checkpoint and (wait := json.loads(r.checkpoint).get("wait")):
        out["waiting_for"] = ref(svc.runs.get(wait.get("run_id")))
    return out


def serialize_run(svc, r: Run, uid: str, chat: Optional[dict] = None) -> dict:
    return {"id": r.id, "workflow_id": r.workflow_id, "input": json.loads(r.input or "null"), "events": json.loads(r.events or "[]"),
            "final_state": json.loads(r.final_state or "null"), "status": r.status, "started": r.started, "ended": r.ended, "source": r.source or "ui", "version": r.workflow_version,
            "metrics": None if r.duration_ms is None else {"duration_ms": r.duration_ms, "tokens_in": r.tokens_in, "tokens_out": r.tokens_out,
                                                           "tokens": (r.tokens_in or 0) + (r.tokens_out or 0), "cost_usd": r.cost_usd, "error_count": r.error_count},
            "trace_id": r.trace_id, "trace_url": trace_url(r.trace_id, r.trace_root), "code_runtime": r.code_runtime, "chat": (chat or {}).get(r.id),
            **svc.links(r, uid)}


def record_run(svc, rid, wid, inp, events, final, status, t0, uid: str = "", checkpoint: dict | None = None, source: str = "ui",
               version: Optional[int] = None, span=None, trace_parent: Optional[dict] = None, trace_events: Optional[list] = None,
               fence: Optional[int] = None) -> dict:
    """Persist the run with its summary metrics and close its trace segment. Returns {metrics, trace_id, trace_url}."""
    if fence is not None and svc.runs.lease_gen(rid) != fence:
        raise StaleLease(rid)  # before any side effect (spans, notifications)
    t1 = time.time()
    metrics = summarize(events, t0, t1)  # from the full events, before capping
    trace_id = trace_root = None
    run_meta = {"id": rid, "workflow_id": wid, "owner": uid, "status": status, "started": t0, "ended": t1, "source": source}
    try:
        if span is not None:
            if checkpoint is not None:
                checkpoint = {**checkpoint, "trace": span.ref}
            trace_id = svc.telemetry.end_run(span, {**run_meta, "started": span.run["started"]}, metrics)
            if trace_id and not span.parent:
                trace_root = span.ids["span_id"]  # the first segment: the trace's root
        elif status not in ("waiting", "paused"):
            trace_id = svc.telemetry.record_run(run_meta, events if trace_events is None else trace_events, metrics, trace_parent)
    except Exception:
        trace_id = None  # tracing must never fail a run
    if trace_id is None and trace_parent:
        trace_id = trace_parent.get("trace_id")
    root = {"trace_root": trace_root} if trace_root else {}  # later segments keep the first one's
    test = source == "test"  # a workflow test answers its own Human nodes and sends nothing
    wave_waits = (checkpoint or {}).get("waits") if isinstance((checkpoint or {}).get("waits"), list) else []
    if status == "waiting" and checkpoint and checkpoint.get("wait"):
        test = True  # waiting for a child run: nobody to ask
    elif status == "waiting" and wave_waits and all(w.get("kind") == "child" for w in wave_waits):
        test = True
    if source == "tool" and not test and (row := svc.runs.get(rid)) is not None and svc.under_test(row):
        test = True
    if svc.notifier is not None and uid and status in ("waiting", "expired") and not test:
        ev = next((e for e in reversed(events) if e.get("type") == "run_waiting"), None)
        try:  # a step AI review may answer is announced by the review instead
            reviewed = status == "waiting" and svc.approvals is not None and svc.approvals.answers_itself(wid, (checkpoint or {}).get("workflow") or {}, ev)
            if not reviewed:
                svc.notifier.run_event("run_waiting" if status == "waiting" else "run_expired", uid, rid, wid, ev)
        except Exception:
            log.exception("notification for run %s failed", rid)  # never fails a run
    jobs: list = []  # AI review / channel requests, started once the run row is stored
    if svc.approvals is not None and uid and not test:
        try:  # the waiting steps are written before the row, so a crash in between never loses them
            if status == "waiting":
                asked = [{"type": "run_waiting", "node": w.get("node"), "prompt": w.get("prompt"), "label": w.get("label"),
                          "tool": w.get("tool"), "arguments": w.get("arguments"), "browser_intent": w.get("browser_intent")}
                         for w in wave_waits if w.get("kind") == "approval"]
                if not asked:
                    ev = next((e for e in reversed(events) if e.get("type") == "run_waiting"), None)
                    if ev and not ev.get("wait"):
                        asked = [ev]
                wf = (checkpoint or {}).get("workflow") or {}
                state = final if isinstance(final, dict) else None
                jobs = [j for ev in asked if (j := svc.approvals.on_waiting(rid, uid, wid, wf, ev, state, start=False))]
            elif status in ("cancelled", "expired", "error", "timeout"):
                svc.approvals.close_run(rid, status)
        except Exception:
            log.exception("approval request for run %s failed", rid)  # never fails a run
    events_full = events  # usage rows come from the same events as the run's totals, before capping
    events = cap_run([cap_event(e) for e in events])
    final = cap_event({"state": final})["state"] if final is not None else None
    svc.runs.add(Run(id=rid, workflow_id=wid or "adhoc", input=dumps(inp), events=dumps(events), code_runtime=code_runtime_of(events),
                     final_state=dumps(final), status=status, started=t0, ended=t1, trace_id=trace_id, owner=uid or None, source=source, workflow_version=version,
                     checkpoint=dumps(checkpoint) if checkpoint else None, resume_job=None, **root, **metrics),
                 **({"fence": fence} if fence is not None else {}))  # resume_job: a kept answer is used up
    if svc.usage is not None and status in TERMINAL:
        rows = run_usage.write(svc.usage, rid, wid, uid, events_full, t1)
        if rows and uid and svc.budgets is not None:
            svc.budgets.check_owner(uid, t1)
    svc.history_changed(wid, rid)
    for job in jobs:
        try:
            svc.approvals.start(job)
        except Exception:
            log.exception("approval request for run %s failed", rid)
    if svc.ledger is not None and status not in ("waiting", "paused"):
        try:
            svc.ledger.purge(rid)  # finished: the ledger only matters while the run can still be recovered
        except Exception:
            log.warning("purging the node ledger of run %s failed", rid)
    return {"metrics": {**metrics, "tokens": metrics["tokens_in"] + metrics["tokens_out"]}, "trace_id": trace_id, "trace_url": trace_url(trace_id, trace_root)}


async def save_progress(svc, rid, events, ev, plan, span) -> None:
    """Persist events so far plus continuation checkpoint for worker recovery."""
    cp = {"kind": "progress", **{k: ev[k] for k in RESUME_KEYS if k in ev}, "workflow": plan.workflow, "ts": time.time(),
          **({"trace": span.ref} if span else {})}
    if dataset_nodes.bindings(plan.workflow):
        cp["dataset_version"] = plan.version
    try:
        await asyncio.to_thread(svc.runs.save_progress, rid, dumps(cap_run([cap_event(e) for e in events])), dumps(cp), plan.fence)
        await asyncio.to_thread(svc.history_changed, plan.workflow_id, rid)
    except StaleLease:
        raise
    except Exception:
        log.warning("saving progress of run %s failed", rid)  # recovery falls back to a restart


def save_live_history(svc, rid, plan, events, started, uid) -> None:
    """Display-only snapshot of a socket chat run, not a queue recovery checkpoint."""
    svc.runs.add(Run(id=rid, workflow_id=plan.workflow_id or "adhoc", input=dumps(plan.input),
                     events=dumps(cap_run([cap_event(e) for e in events])), status="running", started=started,
                     ended=None, owner=uid or None, source=plan.source, workflow_version=plan.version,
                     checkpoint=dumps({"kind": "live_history"}), resume_job=None,
                     duration_ms=None, tokens_in=None, tokens_out=None, cost_usd=None, error_count=None,
                     code_runtime=code_runtime_of(events)))
    svc.history_changed(plan.workflow_id, rid)
