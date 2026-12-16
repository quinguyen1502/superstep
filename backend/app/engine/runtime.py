"""Runtime: stream a compiled workflow as trace events (node_started / node_finished / error / run_finished)."""
from __future__ import annotations
import json, time
from typing import Any, AsyncIterator, Dict, Iterator, List, Optional
from langgraph.checkpoint.memory import InMemorySaver
from .compiler import compile_workflow
from . import agents, foreach, browser_recipes, browser_presentation, dataset_nodes, storage_files
from .effects import Effects
from .errors import Interrupt, ValidationError
from .issues import Issue
from .limits import safe_error
from .reducers import apply as apply_delta
from .usage import merge as merge_usage
from ..core.config import recursion_limit
from ..core.errors import AppError

TRACE_CAP = 16_000  # max JSON chars per traced payload (input/delta) in an event


def cap_payload(obj: Any, limit: int = TRACE_CAP) -> Any:
    """Return obj unchanged if its JSON is small, else a truncated preview marker."""
    try:
        txt = json.dumps(obj, ensure_ascii=False, default=str)
    except Exception:
        txt = str(obj)
    if len(txt) <= limit: return obj
    return {"_truncated": True, "size": len(txt), "preview": txt[:limit]}


PY_TYPES = {"number": (int, float), "integer": (int,), "boolean": (bool,), "list": (list,), "object": (dict,), "string": (str,)}


def check_input(wf: Dict[str, Any], inputs: Any) -> List[str]:
    """Run input must be a JSON object whose known fields match the state schema types."""
    if not isinstance(inputs, dict): return [Issue("INPUT_NOT_OBJECT")]
    browser_recipes.validate_input(wf, inputs)
    errs = []
    for f in wf.get("state", []) or []:
        name, typ = f.get("name"), f.get("type", "string")
        if name in inputs and inputs[name] is not None and typ in PY_TYPES:
            v = inputs[name]; ok = isinstance(v, PY_TYPES[typ]) and not (typ in ("number", "integer") and isinstance(v, bool))
            if not ok: errs.append(Issue("INPUT_TYPE", field=name, type=typ, got=type(v).__name__))
    return errs


class _StreamRunner:
    """Shared state machine turning LangGraph `stream` / `astream` chunks into Studio trace events."""

    def __init__(self, wf: Dict[str, Any], inputs: Dict[str, Any], resolve=None, resume: Dict[str, Any] | None = None,
                 effects: Optional[Effects] = None, ports=None, steps: Optional[int] = None, until: Optional[str] = None,
                 *, async_nodes: bool = False):
        if resume is None and (bad := check_input(wf, inputs)):
            raise ValidationError(bad)
        wf = agents.expand(wf)
        if until and any(n["id"] == until and n.get("type") == "agent" for n in wf["nodes"]):
            until = f"{until}{agents.SEP}{agents.EXIT}"
        self.wf, self.effects, self.ports, self.steps, self.until = wf, effects, ports, steps, until
        self.usage: Dict[str, Dict[str, Any]] = {}
        self.embedding: Dict[str, Dict[str, Any]] = {}
        self.code_out: Dict[str, Dict[str, Any]] = {}
        self.model_attempts: Dict[str, List[dict]] = {}
        held = None
        if resume and ("value" in resume or resume.get("answers") or resume.get("children")):
            held = {k: resume[k] for k in ("node", "value", "answers", "children") if k in resume}
            if isinstance(held.get("answers"), dict): held["answers"] = dict(held["answers"])
            if isinstance(held.get("children"), dict): held["children"] = dict(held["children"])
        self.counts: Dict[str, int] = {k: int(v) for k, v in ((resume or {}).get("counts") or {}).items()}
        if effects is not None: effects.counts = self.counts
        self.app = compile_workflow(
            wf, resolve, self._add_usage,
            entry=resume_nodes(resume) if resume else None, resume=held, effects=effects,
            checkpointer=InMemorySaver(), ports=ports, async_nodes=async_nodes,
        )
        self.nodes = {n["id"]: n for n in wf["nodes"]}
        if until is not None and until not in self.nodes:
            raise ValidationError([f"Node '{until}' is not in the workflow"])
        if resume: inputs = dict(resume.get("state") or {})
        elif agents.START_INPUT in inputs:
            go = inputs[agents.START_INPUT]
            inputs = {k: v for k, v in inputs.items() if k != agents.START_INPUT}
            if isinstance(go, str) and go: inputs[agents.START_KEY] = go
        self.inputs = inputs
        self.state = dict(inputs)
        self.cp_state, self.cp_counts = dict(self.state), dict(self.counts)
        self.first = True
        self.browser_private = browser_presentation.private_workflow(wf, ports)
        self.private_agent = (
            any("filter_ops" in binding for binding in dataset_nodes.bindings(wf).values())
            or bool(storage_files.bindings(wf))
        )
        self.t0 = time.perf_counter()
        self.pending: List[str] = []
        self.done_steps = 0
        self.finished_ids: set[str] = set()
        self.superstep = 0
        self.cfg = {"recursion_limit": recursion_limit() + foreach.step_budget(wf) + agents.step_budget(wf),
                    "configurable": {"thread_id": "run"}}

    def _add_usage(self, nid: str, u: Dict[str, Any]) -> None:
        into = self.embedding if u.get("kind") == "embedding" else self.usage
        into[nid] = merge_usage(into.get(nid), u)

    def _meta(self, nid: str) -> dict:
        return {"node": nid, "label": self.nodes[nid]["data"].get("label"), "node_type": self.nodes[nid]["type"],
                **({"browser_private": True} if self.browser_private else {})}

    def _dataset_summary(self, nid: Optional[str], delta=None, *, failed: bool = False) -> dict:
        node = self.nodes.get(nid) if nid else None
        if node is None or node["type"] != "dataset":
            return {}
        data = node["data"]
        result = (delta or {}).get(data.get("output_field"), {})
        operation = data["operation"]
        count = 0 if failed else 1
        if not failed and operation in {"find_rows", "aggregate_rows"}:
            count = len(result.get("groups" if operation == "aggregate_rows" else "items", []))
        outcome = "failed" if failed else "simulated" if result.get("dry_run") else "completed"
        return {"dataset": {"id": data["dataset_id"], "operation": operation, "count": count, "outcome": outcome}}

    def _started(self, nid: str) -> dict:
        self.counts[nid] = self.counts.get(nid, 0) + 1
        return {"type": "node_started", **self._meta(nid), "iteration": self.counts[nid]}

    def _counts_as_step(self, ids: List[str]) -> bool:
        return any(self.nodes[n]["type"] not in ("start", "end") for n in ids)

    def on_chunk(self, mode: str, chunk: Any) -> tuple[list[dict], bool]:
        if mode == "custom":
            if isinstance(chunk, dict) and chunk.get("node") in self.nodes and chunk.get("model_attempt"):
                self.model_attempts.setdefault(chunk["node"], []).append(chunk["model_attempt"])
            elif isinstance(chunk, dict) and chunk.get("node") in self.nodes and chunk.get("code_output"):
                self.code_out[chunk["node"]] = chunk["code_output"]
            elif isinstance(chunk, dict) and chunk.get("node") in self.nodes and chunk.get("delta"):
                return ([{"type": "node_token", "node": chunk["node"], "iteration": self.counts.get(chunk["node"], 1),
                          "delta": chunk["delta"], "field": self.nodes[chunk["node"]]["data"].get("output_field")}], False)
            return ([], False)
        if mode == "checkpoints":
            nxt = [n for n in (chunk.get("next") or []) if n in self.nodes]
            if not nxt: return ([], False)
            if self._counts_as_step(self.pending): self.done_steps += 1
            if (self.steps is not None and self.done_steps >= self.steps) or (self.until is not None and self.until in self.pending):
                return ([{"type": "run_paused", "node": nxt[0], "nodes": nxt, "state": cap_payload(agents.visible(self.state)),
                          "checkpoint": {"node": nxt[0], "nodes": nxt, "state": dict(self.state), "counts": dict(self.counts)}}], True)
            self.cp_state, self.cp_counts = dict(self.state), dict(self.counts)
            events: list[dict] = []
            if not self.first and any(self.nodes[n]["type"] not in ("start", "end") for n in nxt):
                events.append({"type": "_checkpoint", "node": nxt[0], "nodes": nxt, "state": dict(self.state), "counts": dict(self.counts)})
            self.first = False; self.pending = nxt; self.t0 = time.perf_counter(); self.superstep += 1
            events.extend(self._started(n2) for n2 in nxt)
            return (events, False)
        events = []
        before = dict(self.state)
        for nid, delta in chunk.items():
            if nid not in self.nodes: continue
            delta = delta or {}
            self.state = apply_delta(self.state, delta, self.wf.get("state") or [])
            reused = self.effects is not None and nid in self.effects.reused
            if reused: self.effects.reused.discard(nid)
            self.finished_ids.add(nid)
            is_browser_mcp = (
                self.nodes[nid]["type"] == "mcp" and self.browser_private and self.ports is not None
                and self.ports.browser is not None and self.ports.browser.is_browser(self.nodes[nid]["data"].get("server_id"))
            )
            events.append({
                "type": "node_finished", **self._meta(nid), "iteration": self.counts.get(nid, 1), "superstep": self.superstep,
                "duration_ms": round((time.perf_counter() - self.t0) * 1000, 2),
                "input": cap_payload(agents.visible(before) if self.private_agent else before),
                "delta": cap_payload(agents.visible(delta)),
                **({"browser": browser_presentation.detail(self.nodes[nid]["data"].get("tool"), delta.get(self.nodes[nid]["data"].get("output_field")) or {})}
                   if is_browser_mcp else {}),
                **self._dataset_summary(nid, delta),
                **({"agent": cap_payload(step)} if (step := agents.step_of(delta)) else {}),
                **({"usage": self.usage.pop(nid)} if nid in self.usage else {}),
                **({"embedding_usage": self.embedding.pop(nid)} if nid in self.embedding else {}),
                **({"reused": True} if reused else {}),
                **({"model_attempts": self.model_attempts.pop(nid)} if nid in self.model_attempts else {}),
                **({"code_output": cap_payload(self.code_out.pop(nid))} if nid in self.code_out else {}),
            })
        return (events, False)

    def on_interrupt(self, i: Interrupt) -> dict:
        holds = _holds(self.effects, i)
        primary = next((h for h in holds if h["kind"] == "approval"), holds[0])
        cp = {"node": primary["node"], "nodes": self.pending or [primary["node"]], "state": self.cp_state, "counts": self.cp_counts}
        browser_intents = {hold["node"]: hold["browser_intent"] for hold in holds if hold.get("browser_intent")}
        if browser_intents: cp["browser_intents"] = browser_intents
        if len(holds) == 1 and primary.get("browser_intent"): cp["browser_intent"] = primary["browser_intent"]
        if len(holds) > 1: cp["waits"] = holds
        elif holds[0]["kind"] == "child": cp["wait"] = {"kind": "child", "run_id": holds[0]["run_id"]}
        extra = {k: primary[k] for k in ("label", "tool", "arguments", "workflow_id", "browser_intent") if primary.get(k) is not None}
        if len(holds) == 1 and primary["kind"] == "child": extra["wait"] = {"kind": "child", "run_id": primary["run_id"]}
        return {"type": "run_waiting", **self._meta(primary["node"]), "prompt": primary.get("prompt") or "",
                **{k: cap_payload(v) for k, v in extra.items()}, "state": cap_payload(agents.visible(self.state)), "checkpoint": cp,
                **({"browser": browser_presentation.facts({"operation": primary.get("tool"), "status": "approval_required"})}
                   if primary.get("browser_intent") else {})}

    def on_error(self, e: Exception) -> dict:
        if getattr(e, "fenced", False): raise e
        nid = self.pending[-1] if self.pending else None
        return {"type": "error", **(self._meta(nid) if nid in self.nodes else {}), "iteration": self.counts.get(nid, 1) if nid else None,
                "duration_ms": round((time.perf_counter() - self.t0) * 1000, 2),
                "input": cap_payload(agents.visible(self.state) if self.private_agent else dict(self.state)),
                "code": getattr(e, "code", "NODE_FAILED"), "errors": [safe_error(e)],
                **({"error": {**e.to_dict(), "message": safe_error(e)}}
                   if isinstance(e, AppError) and e.code == "DATASET_FILTER_INVALID" else {}),
                **self._dataset_summary(nid, failed=True),
                **_provider_of(e, self.nodes[nid]["data"] if nid in self.nodes else {}),
                **({"browser": e.browser} if isinstance(getattr(e, "browser", None), dict) else {}),
                **({"model_attempts": self.model_attempts.pop(nid)} if nid in self.model_attempts else {}),
                **({"code_output": cap_payload(e.output)} if getattr(e, "output", None) else {})}

    def on_complete(self) -> dict:
        if self.until and self.until not in self.finished_ids:
            msg = f"The run finished without reaching node '{self.until}'"
            return {"type": "error", "node": self.until, "code": "RUN_NODE_NOT_REACHED", "errors": [msg],
                    "error": {"code": "RUN_NODE_NOT_REACHED", "message": msg, "details": {"node": self.until}}}
        try:
            final = browser_recipes.outputs(self.wf, agents.visible(foreach.visible(self.state)))
        except Exception as error:
            return {"type": "error", "code": getattr(error, "code", "NODE_FAILED"), "errors": [safe_error(error)]}
        return {"type": "run_finished", "state": final}


def run_stream(wf: Dict[str, Any], inputs: Dict[str, Any], resolve=None, resume: Dict[str, Any] | None = None,
               effects: Optional[Effects] = None, ports=None, steps: Optional[int] = None, until: Optional[str] = None) -> Iterator[dict]:
    """Yield per-node events synchronously (used by direct engine tests and fallback paths)."""
    runner = _StreamRunner(wf, inputs, resolve, resume, effects, ports, steps, until, async_nodes=False)
    try:
        for mode, chunk in runner.app.stream(runner.inputs, runner.cfg, stream_mode=["updates", "checkpoints", "custom"]):
            events, stop = runner.on_chunk(mode, chunk)
            for ev in events: yield ev
            if stop: return
    except Interrupt as i:
        yield runner.on_interrupt(i); return
    except Exception as e:
        yield runner.on_error(e); return
    yield runner.on_complete()


async def arun_stream(wf: Dict[str, Any], inputs: Dict[str, Any], resolve=None, resume: Dict[str, Any] | None = None,
                      effects: Optional[Effects] = None, ports=None, steps: Optional[int] = None,
                      until: Optional[str] = None) -> AsyncIterator[dict]:
    """Yield per-node events asynchronously directly on the caller's event loop."""
    runner = _StreamRunner(wf, inputs, resolve, resume, effects, ports, steps, until, async_nodes=True)
    try:
        async for mode, chunk in runner.app.astream(runner.inputs, runner.cfg, stream_mode=["updates", "checkpoints", "custom"]):
            events, stop = runner.on_chunk(mode, chunk)
            for ev in events: yield ev
            if stop: return
    except Interrupt as i:
        yield runner.on_interrupt(i); return
    except Exception as e:
        yield runner.on_error(e); return
    yield runner.on_complete()


def _holds(effects, i: Interrupt) -> List[dict]:
    """Every pause of the superstep. Slots record theirs before raising; the exception covers a pause that did not."""
    found: Dict[str, dict] = {}
    if effects is not None:
        for h in effects.holds:
            if isinstance(h, dict) and h.get("node"): found[str(h["node"])] = h
    if i.node not in found:
        extra = i.extra or {}
        wait = extra.get("wait") if isinstance(extra.get("wait"), dict) else {}
        if wait.get("kind") == "child":
            found[i.node] = {"node": i.node, "kind": "child", "run_id": wait.get("run_id"), "prompt": i.prompt,
                             **{k: extra[k] for k in ("label", "tool", "arguments", "workflow_id", "browser_intent") if k in extra}}
        else:
            found[i.node] = {"node": i.node, "kind": "approval", "prompt": i.prompt,
                             **{k: extra[k] for k in ("label", "tool", "arguments", "browser_intent") if k in extra}}
    return list(found.values())


def resume_nodes(resume: Dict[str, Any]) -> List[str]:
    """Entry nodes of a resume/recovery checkpoint (older checkpoints only have "node")."""
    return list(resume.get("nodes") or [resume["node"]])


def _provider_of(e: Exception, data: dict) -> dict:
    """Provider and model of a failed model call (a ProviderError), for the run's metrics; nothing for other errors."""
    params = getattr(e, "params", None)
    if not isinstance(params, dict) or not isinstance(params.get("provider"), str): return {}
    return {"provider": params["provider"], "model": params.get("model") or data.get("model") or ""}
