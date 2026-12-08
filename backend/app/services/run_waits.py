"""Human-in-the-loop waits, waves, child-run resumption, expiry, fork, and recovery planning."""
import json, time
from typing import Optional
from ..core import config
from ..core import permissions as P
from ..core.errors import AppError
from ..core.logging import get_logger
from ..engine.limits import size
from ..models import Run
from . import time_travel
from .job_queue import enqueue_resume
from .run_plan import RESUME_KEYS, RunPlan, approval_node, follow_up_wait, human_response

log = get_logger("runs")


def child_value(r: Run) -> dict:
    """What the parent's tool step gets from a finished child: its status, final state or error, and usage."""
    err = next((e for e in reversed(json.loads(r.events or "[]")) if isinstance(e, dict) and e.get("type") == "error"), None)
    error = ((err.get("error") or {}).get("message") or "; ".join(err.get("errors") or [])) if err else None
    usage = None
    if (r.tokens_in or 0) + (r.tokens_out or 0):
        usage = {"provider": "workflow", "model": r.workflow_id, "tokens_in": r.tokens_in or 0, "tokens_out": r.tokens_out or 0,
                 "tokens": (r.tokens_in or 0) + (r.tokens_out or 0), "cost_usd": r.cost_usd, "estimated": False}
    return {"child_run_id": r.id, "status": r.status, "output": json.loads(r.final_state or "null"),
            **({"error": error} if error else {}), **({"usage": usage} if usage else {})}


def absorb_wave(svc, rid: str, node: Optional[str] = None, value=None, child: Optional[dict] = None) -> tuple[str, bool]:
    """Store one settled wait of a wave ('plain' | 'stay' | 'go', wrote_bool)."""
    def apply(cp: dict) -> tuple[str, bool]:
        waits = cp.get("waits")
        if not isinstance(waits, list):
            return "plain", False
        if not waits:
            return ("go" if cp.get("wave_ready") else "plain"), False
        if child is not None:
            cid = child.get("child_run_id")
            hit = next((w for w in waits if w.get("kind") == "child" and w.get("run_id") == cid), None)
            if hit is None:
                return ("go" if cp.get("wave_ready") else "stay"), False
            cp.setdefault("children", {})[hit["node"]] = child
        else:
            hit = next((w for w in waits if w.get("kind") == "approval" and w.get("node") == node), None)
            if hit is None:
                return ("go" if cp.get("wave_ready") else "stay"), False
            cp.setdefault("answers", {})[hit["node"]] = value
        cp["waits"] = [w for w in waits if w is not hit]
        if cp["waits"]:
            cp["_next_wait"] = follow_up_wait(cp)  # the panel's next question; update_waiting appends it and drops the key
            return "stay", True
        cp["wave_ready"] = True
        return "go", True
    got = svc.runs.update_waiting(rid, apply)
    return got if isinstance(got, tuple) else ("plain", False)


def wave_plan(svc, r: Run, steps: Optional[int], until: Optional[str]) -> RunPlan:
    """The one resume of a settled wave: every stored answer and child result, re-entering every slot."""
    cp = json.loads(r.checkpoint or "{}")
    uid = r.owner or ""
    res = svc.run_resources(r, uid)
    resume = {k: cp[k] for k in RESUME_KEYS if k in cp}
    resume["answers"] = dict(cp.get("answers") or {})
    resume["children"] = dict(cp.get("children") or {})
    return RunPlan(r.workflow_id if r.workflow_id != "adhoc" else None, cp["workflow"], json.loads(r.input or "{}"),
                   svc.credentials.resolver(res) if svc.credentials else None,
                   run_id=r.id, previous=r, resume=resume, source=r.source or "ui", version=r.workflow_version,
                   trace_parent=cp.get("trace"), ports=svc.run_ports(r, uid), steps=steps, until=until)


def resume_parent(svc, rid: str) -> bool:
    """Queue the resume of the run waiting for child `rid`, once the child has ended."""
    r = svc.runs.get(rid)
    if r is None or not r.parent_run_id or r.status in ("queued", "running", "waiting", "paused") or svc.jobs is None:
        return False
    p = svc.runs.get(r.parent_run_id)
    if p is None or p.status != "waiting":
        return False
    cp = json.loads(p.checkpoint or "{}")
    if isinstance(cp.get("waits"), list):
        if svc.absorb_wave(p.id, child=svc.child_value(r))[0] != "go":
            return False
        enqueue_resume(svc.runs, svc.jobs().enqueue, {"kind": "resume", "run_id": p.id, "owner": p.owner, "wave": True})
        return True
    if ((cp.get("wait") or {}).get("run_id")) != rid:
        return False
    enqueue_resume(svc.runs, svc.jobs().enqueue, {"kind": "resume", "run_id": p.id, "owner": p.owner, "child": svc.child_value(r)})
    return True


def cancel_children(svc, rid: str) -> None:
    """A parent that ends without its child's result takes its unfinished children (and theirs) with it."""
    for ch in svc.runs.children(rid):
        try:
            if ch.status == "queued":
                svc.runs.set_status(ch.id, "cancelled")
                svc.cancel_children(ch.id)
            elif ch.status in ("waiting", "paused"):
                svc._close_waiting(ch, {"type": "run_cancelled", "ts": time.time(), "reason": "parent"}, "cancelled", ch.owner or "")
            elif ch.status == "running":
                svc.bus.request_cancel(ch.id)
        except Exception:
            log.exception("cancelling child run %s failed", ch.id)


def plan_fork(svc, uid: str, fork, steps: Optional[int], until: Optional[str]) -> RunPlan:
    """A new run of the same workflow that starts at a checkpoint of `fork.run_id`, with its state or an edited one."""
    if not isinstance(fork, dict):
        raise AppError("RUN_REQUEST_INVALID")
    r = svc._readable_run(fork.get("run_id"), uid)
    cps = time_travel.checkpoints(json.loads(r.events or "[]"))
    i = fork.get("checkpoint")
    if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(cps) or not cps[i]["forkable"]:
        raise AppError("CHECKPOINT_NOT_FOUND")
    cp = cps[i]
    state = fork.get("state", cp["state"])
    if not isinstance(state, dict) or state.get("_truncated"):
        raise AppError("RUN_INPUT_INVALID")
    if size(state) > config.input_max():
        raise AppError("RUN_INPUT_TOO_LARGE", max_kb=config.input_max() // 1024)
    req = {"workflow_id": r.workflow_id, "input": {}}
    try:
        plan = svc.plan(uid, {**req, "version": r.workflow_version} if r.workflow_version else req)
    except AppError as e:
        if e.code != "VERSION_NOT_FOUND":
            raise
        plan = svc.plan(uid, req)  # the version is gone (or not readable): the saved workflow
    if plan.imported:
        raise AppError("RUN_FORK_UNSUPPORTED")
    ids = {n.get("id") for n in plan.workflow.get("nodes") or []}
    if not set(cp["nodes"]) <= ids:
        raise AppError("CHECKPOINT_NOT_FOUND")
    plan.input, plan.steps, plan.until = state, steps, until
    plan.resume = {"node": cp["nodes"][0], "nodes": cp["nodes"], "state": state, "counts": cp["counts"]}
    plan.forked = {"run_id": r.id, "checkpoint": i, "nodes": cp["nodes"], "edited": state != cp["state"]}
    return plan


def waiting_run(svc, rid: str, uid: str) -> Run:
    r = svc.runs.get(rid)
    if r is None or r.owner != uid:
        raise AppError("RUN_NOT_FOUND")  # owner only
    if r.status != "waiting" or not r.checkpoint:
        raise AppError("RUN_NOT_WAITING")
    if svc.expire_if_stale(r):
        raise AppError("RUN_EXPIRED")
    return r


def is_stale(r: Run, now: float | None = None) -> bool:
    ttl = config.wait_ttl()
    return bool(ttl) and (r.ended or r.started or 0) < (now or time.time()) - ttl


def expire_if_stale(svc, r: Run) -> bool:
    """Expire a waiting run past STUDIO_WAIT_TTL now (lazily on access). True when it did."""
    if not svc._is_stale(r):
        return False
    svc._expire(r)
    return True


def close_waiting(svc, r: Run, ev: dict, status: str, uid: str) -> None:
    """End a waiting run without executing it (cancel / expiry): one more trace segment, no node spans."""
    cp = json.loads(r.checkpoint or "{}")
    if svc.browser:
        svc.browser.close_run(r.id)
    svc.record(r.id, r.workflow_id, json.loads(r.input or "{}"), json.loads(r.events or "[]") + [ev], None, status, r.started, uid,
               source=r.source or "ui", version=r.workflow_version, trace_parent=cp.get("trace"), trace_events=[] if cp.get("trace") else None)
    if (cp.get("wait") or {}).get("kind") == "child" or any(
            isinstance(w, dict) and w.get("kind") == "child" for w in cp.get("waits") or []):
        svc.cancel_children(r.id)
    if r.parent_run_id:
        svc.resume_parent(r.id)  # a child that ended this way still answers its parent


def expire_waiting(svc) -> int:
    """Expire runs that waited longer than STUDIO_WAIT_TTL (periodic sweep + lazily on access). Returns the count."""
    ttl = config.wait_ttl()
    if not ttl:
        return 0
    stale = svc.runs.list_waiting_before(time.time() - ttl)
    for r in stale:
        svc._expire(r)
    return len(stale)


def plan_paused(svc, r: Run, uid: str, steps: Optional[int], until: Optional[str] = None) -> RunPlan:
    """Continue a one-step pause. No human response, and no approval notification."""
    if not r.checkpoint:
        raise AppError("RUN_NOT_WAITING")
    cp = json.loads(r.checkpoint)
    resume = {k: cp[k] for k in RESUME_KEYS if k in cp}
    if not (resume.get("node") or resume.get("nodes")):
        raise AppError("RUN_NOT_WAITING")
    res = svc.run_resources(r, uid)
    return RunPlan(r.workflow_id if r.workflow_id != "adhoc" else None, cp["workflow"], json.loads(r.input or "{}"),
                   svc.credentials.resolver(res) if svc.credentials else None,
                   run_id=r.id, previous=r, resume=resume, source=r.source or "ui", steps=steps, until=until,
                   version=r.workflow_version, trace_parent=cp.get("trace"), ports=svc.run_ports(r, uid))


def plan_resume(svc, uid: str, rid: str, response, via_channel: bool = False, steps: Optional[int] = None, until: Optional[str] = None,
                child: Optional[dict] = None, node: Optional[str] = None, wave: bool = False, allow_form: bool = False) -> RunPlan:
    """Plan resumption for a paused run, wave answer/child settlement, or single waiting node."""
    row = svc.runs.get(rid)
    if row is not None and row.status == "paused" and not via_channel:
        if row.owner != uid:
            raise AppError("RUN_NOT_FOUND")  # owner only, same as a human resume
        return svc._plan_paused(row, uid, steps, until)
    if wave:
        r = svc.waiting_run(rid, uid)
        if not json.loads(r.checkpoint or "{}").get("wave_ready"):
            raise AppError("RUN_NOT_WAITING")
        return svc._wave_plan(r, steps, until)
    if child is None and response is not None:
        response = human_response(response, allow_form=allow_form)
    r = svc.waiting_run(rid, uid)
    cp = json.loads(r.checkpoint)
    if isinstance(cp.get("waits"), list):
        if child is not None:
            outcome, wrote = svc.absorb_wave(rid, child=child)
        else:
            node = approval_node(cp, node)  # never guess among several: the panel names the question it is showing
            if node is None or response is None:
                raise AppError("RUN_NOT_WAITING")
            outcome, wrote = svc.absorb_wave(rid, node=node, value=response)
            if wrote and svc.approvals is not None and not via_channel:
                svc.approvals.answered_slot(rid, node)  # stored first: a lost claim does not drop the answer
                if svc.browser and svc.browser.approvals:
                    svc.browser.approvals.direct_decision(rid, node, uid, response)
        if outcome == "stay":
            fresh = svc.runs.get(rid)
            evs = json.loads(fresh.events or "[]") if fresh is not None else []
            pending = evs[-1] if evs and isinstance(evs[-1], dict) and evs[-1].get("type") == "run_waiting" else None
            return RunPlan(r.workflow_id, cp.get("workflow") or {}, {}, run_id=rid, pending_wave=True, pending_event=pending)
        if outcome == "go":
            return svc._wave_plan(svc.runs.get(rid), steps, until)
        raise AppError("RUN_NOT_WAITING")  # the wave changed under this answer; do not close the other slots
    if child is None:
        response = human_response(response, allow_form=allow_form)
    r = svc.waiting_run(rid, uid)
    cp = json.loads(r.checkpoint)
    wait = cp.get("wait") or {}
    if (child is None) == (wait.get("kind") == "child") or (child is not None and wait.get("run_id") != child.get("child_run_id")):
        raise AppError("RUN_NOT_WAITING")
    if child is not None:
        response = child
    elif svc.approvals is not None and not via_channel:  # answered in the studio: the channel buttons stop working
        if svc.approvals.decided_elsewhere(rid) or not svc.approvals.claim(rid):
            raise AppError("RUN_NOT_WAITING")  # first answer wins
        svc.approvals.close_run(rid, "answered")
        if svc.browser and svc.browser.approvals:
            svc.browser.approvals.direct_decision(rid, str(cp.get("node") or ""), uid, response)
    res = svc.run_resources(r, uid)
    return RunPlan(r.workflow_id if r.workflow_id != "adhoc" else None, cp["workflow"], json.loads(r.input or "{}"),
                   svc.credentials.resolver(res) if svc.credentials else None,
                   run_id=rid, previous=r, resume={**{k: cp[k] for k in RESUME_KEYS if k in cp}, "value": response}, source=r.source or "ui",
                   version=r.workflow_version, trace_parent=cp.get("trace"), ports=svc.run_ports(r, uid))


def plan_recover(svc, r: Run, fence: Optional[int] = None, attempt: int = 2) -> RunPlan:
    """Plan recovery for an interrupted queue job from its progress checkpoint or initial snapshot."""
    cp = json.loads(r.checkpoint or "null") or {}
    recipe_snapshot = cp.get("kind") == "browser_recipe"
    snapshot = cp.get("workflow") if r.parent_run_id or recipe_snapshot else None  # child/accepted recipe snapshots survive before first progress
    if cp.get("kind") != "progress":
        cp = {}
    version = cp.get("dataset_version", r.workflow_version)
    lost = cp.get("trace")
    if lost:
        try:
            svc.telemetry.close_lost(lost, cp.get("ts") or time.time())
        except Exception:
            log.warning("exporting the lost segment of run %s failed", r.id)
    common = dict(run_id=r.id, source=r.source or "api", trace_parent=lost, checkpointing=True, fence=fence, attempt=attempt)
    if not (cp.get("node") or cp.get("nodes")):  # nothing finished yet: restart from the beginning
        if "dataset_version" in cp:
            uid = r.owner or ""
            svc._workflow(r.workflow_id, uid, P.RUN)
            return RunPlan(r.workflow_id, cp["workflow"], json.loads(r.input or "{}"),
                           svc.credentials.resolver(svc.run_resources(r, uid)) if svc.credentials else None,
                           version=version, ports=svc.run_ports(r, uid), **common)
        if snapshot is not None:
            plan = svc.plan_recipe(r) if recipe_snapshot and not r.parent_run_id else svc.plan_child(r)
            for k, v in common.items():
                setattr(plan, k, v)
            return plan
        pin = {"version": r.workflow_version} if r.source == "test" and r.workflow_version else {}  # a test run keeps its version
        plan = svc.plan(r.owner or "", {"workflow_id": r.workflow_id, "input": json.loads(r.input or "{}"), **pin})
        for k, v in common.items():
            setattr(plan, k, v)
        return plan
    return RunPlan(r.workflow_id if r.workflow_id != "adhoc" else None, cp["workflow"], json.loads(r.input or "{}"),
                   svc.credentials.resolver(svc.run_resources(r, r.owner or "")) if svc.credentials else None, previous=r,
                   resume={k: cp[k] for k in RESUME_KEYS if k in cp}, version=version, recovered=True,
                   ports=svc.run_ports(r, r.owner or ""), **common)


def pending_runs(svc, uid: str) -> list[dict]:
    """Runs of this user waiting for a human response (newest first)."""
    out = []
    svc.expire_waiting()
    for r in svc.runs.list_waiting(uid):
        ev = next((e for e in reversed(json.loads(r.events or "[]")) if e.get("type") == "run_waiting"), {})
        if ev.get("wait"):
            continue  # waiting for a child run, not for a person
        w = svc.workflows.get(r.workflow_id) if r.workflow_id and r.workflow_id != "adhoc" else None
        out.append({"id": r.id, "workflow_id": r.workflow_id, "workflow_name": w.name if w else None, "node": ev.get("node"),
                    "label": ev.get("label"), "prompt": ev.get("prompt"), "started": r.started, "waiting_since": r.ended})
    return out
