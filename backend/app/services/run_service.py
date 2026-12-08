"""Run lifecycle: resolve what to run, execute it off-thread with cancel/timeout, persist history.

Transport-agnostic: the WebSocket controller passes `send(ev)` and `listen()` callables.
"""
import json, time, uuid
from typing import Awaitable, Callable, Optional
from ..core import config
from ..core import permissions as P
from ..core.errors import AppError
from ..engine import agents, dataset_nodes, subgraphs
from ..engine.errors import ValidationError
from ..engine.limits import size
from ..engine.ports import Ports
from ..models import Run
from ..repositories import RunRepository, WorkflowRepository
from . import run_execution, run_history, run_waits
from .email_quota import take_email_quota
from .run_bus import InMemoryRunBus, RunBus
from .run_plan import (
    CANCEL_API, FENCED, RESPONSE_MAX, RESUME_KEYS, RunPlan,
    code_runtime_of, error_event, human_response, parse_steps, parse_until, request_node, write_in_thread,
)
from .telemetry import Telemetry
from .workflow_diff import same_content

__all__ = [
    "CANCEL_API", "FENCED", "RESPONSE_MAX", "RESUME_KEYS", "RunPlan", "RunService",
    "code_runtime_of", "error_event", "human_response",
]


class RunService:
    def __init__(self, workflows: WorkflowRepository, runs: RunRepository, credentials=None, bus: RunBus | None = None,
                 telemetry: Telemetry | None = None, versions=None, notifier=None, ledger=None, approvals=None,
                 deliveries: Optional[Callable[[], object]] = None, knowledge=None, mcp=None, access=None, policy=None, quota=None, audit=None,
                 tests: Optional[Callable[[], object]] = None, chat: Optional[Callable[[], object]] = None,
                 jobs: Optional[Callable[[], object]] = None, browser=None, usage=None, budgets=None, dataset_runtime=None,
                 storage_runtime=None, code_environment=None):
        """credentials: CredentialService (optional; without it, nodes with credential_id fail clearly).
        bus: RunBus for cross-process cancel + event fan-out (in-memory when not given)."""
        self.workflows, self.runs, self.credentials = workflows, runs, credentials
        self.budgets = budgets
        self.dataset_runtime = dataset_runtime
        self.storage_runtime = storage_runtime
        self.code_environment = code_environment
        self.usage = usage
        self.bus = bus or InMemoryRunBus()
        self.versions = versions
        self.telemetry = telemetry or Telemetry(exporters=[], metric_readers=[])
        self.notifier = notifier
        self.ledger = ledger
        self.deliveries = deliveries
        self.approvals = approvals
        self.knowledge = knowledge
        self.audit = audit
        self.browser = browser
        self.mcp = mcp
        self.policy = policy
        self.access = access
        self.quota = quota
        self.tests = tests
        self.chat = chat
        self.jobs = jobs

    # ---- cancel from any API process (POST /api/runs/{id}/cancel) ----
    def cancel(self, rid: str, uid: str) -> None:
        row = self.runs.get(rid) if self.bus.owner(rid) is None else None
        if row is not None and row.status == "queued" and row.owner == uid:
            self.runs.set_status(rid, "cancelled")
            if row.parent_run_id:
                self.resume_parent(rid)
            return None
        if row is not None and row.status == "paused":
            if row.owner != uid:
                raise AppError("RUN_NOT_FOUND")
            return self._close_waiting(row, {"type": "run_cancelled", "ts": time.time(), "reason": "api"}, "cancelled", uid)
        if row is not None:
            return self.cancel_waiting(rid, uid)
        if self.bus.owner(rid) != uid:
            raise AppError("RUN_NOT_FOUND")
        self.bus.request_cancel(rid)
        if self.browser:
            self.browser.close_run(rid)

    # ---- planning / validation of the client request ----
    def plan(self, uid: str, req, *, allow_form: bool = False) -> RunPlan:
        if not isinstance(req, dict):
            raise AppError("RUN_REQUEST_INVALID")
        steps = parse_steps(req)
        until = parse_until(req)
        if req.get("chat_session_id"):
            return self._plan_chat(uid, req, steps, until)
        if req.get("fork") is not None:
            return self._plan_fork(uid, req["fork"], steps, until)
        if req.get("resume_run_id"):
            return self.plan_resume(uid, req["resume_run_id"], req.get("response"), steps=steps, until=until,
                                    node=request_node(req), allow_form=allow_form)
        wid = req.get("workflow_id")
        row = None
        if wid:
            row = self._workflow(wid, uid, P.RUN)
        elif self.access is not None:
            self.access.require(uid, P.WORKFLOWS_CREATE)
        inp = req.get("input", {})
        if not isinstance(inp, dict):
            raise AppError("RUN_INPUT_INVALID")
        if size(inp) > config.input_max():
            raise AppError("RUN_INPUT_TOO_LARGE", max_kb=config.input_max() // 1024)
        stored = json.loads(row.data or "{}") if row else {}
        edits = row is None or self.access is None or self.access.may(wid, uid, P.EDIT)
        if config.demo_mode() and not stored.get("source"):
            edits = True
        wf = stored if stored.get("source") or not edits else (req.get("workflow") or stored)
        if not isinstance(wf, dict) or size(wf) > config.workflow_max():
            raise AppError("WORKFLOW_TOO_LARGE", max_kb=config.workflow_max() // 1024)
        if config.demo_mode() and P.code_sources(wf):
            raise AppError("DEMO_CODE_DISABLED")
        n = req.get("version")
        if n is not None:
            v = self.versions.get(wid, n) if wid and edits and self.versions is not None and isinstance(n, int) and not isinstance(n, bool) else None
            if v is None:
                raise AppError("VERSION_NOT_FOUND")
            wf = json.loads(v.data or "{}")
        from ..engine import browser_recipes
        browser_recipes.validate_input(wf, inp)
        version = n if n is not None else self._version_of(wid, wf)
        if version is None and self.dataset_runtime is not None:
            self.dataset_runtime.authorize_changes(uid, stored, wf)
        res = row.owner if row is not None and row.owner else uid
        wf, invalid = self._expand(res, wid, wf)
        if (steps is not None or until) and (wf.get("source") or {}).get("kind") == "langgraph_import":
            raise AppError("RUN_REQUEST_INVALID")
        return RunPlan(wid, wf, inp, self.credentials.resolver(res) if self.credentials else None, version=version, invalid=invalid,
                       ports=self.ports(res, uid), steps=steps, until=until)

    def _plan_chat(self, uid: str, req: dict, steps, until) -> RunPlan:
        """Plan a chat message or visitor HITL response turn."""
        web = self.chat().web if self.chat else None
        sid = req["chat_session_id"]
        if web is None or not isinstance(sid, str):
            raise AppError("CHAT_NOT_ENABLED")
        if req.get("resume_run_id"):
            if req.get("attachment_ids"):
                raise AppError("RUN_REQUEST_INVALID")
            web.check_answer(uid, sid, str(req["resume_run_id"]))
            plan = self.plan_resume(uid, req["resume_run_id"], req.get("response"), steps=steps, until=until, node=request_node(req))
            web.record_answer(sid, str(req["resume_run_id"]), req.get("response"))
            return plan
        prep = web.input_for(uid, sid, req.get("message"), req.get("attachment_ids"), edit_operation_id=req.get("edit_operation_id"))
        plan = self.plan(uid, {"workflow_id": prep["workflow_id"], "input": prep["input"]})
        plan.run_id, plan.source = prep.get("run_id") or uuid.uuid4().hex[:10], "chat"
        web.record(uid, sid, prep["text"], plan.run_id, prep["attachment_ids"])
        return plan

    def _workflow(self, wid: str, uid: str, action: str = P.VIEW):
        if self.access is not None:
            return self.access.workflow(wid, uid, action)
        row = self.workflows.get_owned(wid, uid)
        if row is None:
            raise AppError("WORKFLOW_NOT_FOUND")
        return row

    def resources_of(self, wid: Optional[str], uid: str) -> str:
        row = self.workflows.get(wid) if wid and wid != "adhoc" else None
        return row.owner if row is not None and row.owner else uid

    def ports(self, uid: str, actor: Optional[str] = None) -> Ports:
        org = self.policy.org_allowed(actor or uid) if self.policy is not None else True
        web = self.chat().web if self.chat else None
        return Ports(retrieve=self.knowledge.retriever(uid) if self.knowledge else None, mcp_call=self.mcp.caller(uid, org) if self.mcp else None,
                     mcp_effect_call=self.mcp.effect_caller(uid, org) if self.mcp else None,
                     email_quota=self.email_quota(uid), code_audit=self.code_audit(actor or uid), code_environment=self.code_environment,
                     attachment=web.file_loader(uid) if web is not None else None)

    def top_run(self, r: Run) -> Run:
        for _ in range(subgraphs.MAX_DEPTH + 2):
            p = self.runs.get(r.parent_run_id) if r.parent_run_id else None
            if p is None:
                return r
            r = p
        return r

    def run_resources(self, r: Run, uid: str) -> str:
        top = self.top_run(r) if r.parent_run_id else r
        return self.resources_of(top.workflow_id, top.owner or uid if top is not r else uid)

    def under_test(self, r: Run) -> bool:
        return bool(r.parent_run_id) and self.top_run(r).source == "test"

    def run_ports(self, r: Run, uid: str) -> Ports:
        ports = self.ports(self.run_resources(r, uid), uid)
        top = self.top_run(r) if r.parent_run_id else r
        test = self.tests().test_job(top.id) if top.source == "test" and self.tests else None
        if test is not None:
            ports.test, ports.mock_models = True, bool(test.get("mock"))
        return ports

    def _child_starter(self, rid: str, plan: RunPlan, uid: str):
        return run_execution.child_starter(self, rid, plan, uid)

    def plan_child(self, r: Run) -> RunPlan:
        cp = json.loads(r.checkpoint or "{}")
        uid = r.owner or ""
        res = self.run_resources(r, uid)
        from ..engine import browser_recipes
        browser_recipes.validate_input(cp.get("workflow") or {}, json.loads(r.input or "{}"))
        return RunPlan(r.workflow_id, cp.get("workflow") or {}, json.loads(r.input or "{}"),
                       self.credentials.resolver(res) if self.credentials else None,
                       run_id=r.id, source="tool", version=r.workflow_version, ports=self.run_ports(r, uid))

    def plan_recipe(self, r: Run) -> RunPlan:
        self._workflow(r.workflow_id, r.owner or "", P.RUN)
        plan = self.plan_child(r)
        plan.source = r.source or "api"
        return plan

    def child_value(self, r: Run) -> dict: return run_waits.child_value(r)
    def absorb_wave(self, rid: str, node: Optional[str] = None, value=None, child: Optional[dict] = None) -> tuple[str, bool]: return run_waits.absorb_wave(self, rid, node, value, child)
    def _wave_plan(self, r: Run, steps: Optional[int], until: Optional[str]) -> RunPlan: return run_waits.wave_plan(self, r, steps, until)
    def resume_parent(self, rid: str) -> bool: return run_waits.resume_parent(self, rid)
    def cancel_children(self, rid: str) -> None: run_waits.cancel_children(self, rid)

    @staticmethod
    def apply_test(plan: RunPlan, test: Optional[dict]) -> RunPlan:
        if test is None:
            return plan
        plan.source = "test"
        plan.ports = plan.ports or Ports()
        plan.ports.test, plan.ports.mock_models = True, bool(test.get("mock"))
        return plan

    def code_audit(self, uid: str) -> Optional[Callable[[], None]]:
        if self.audit is None:
            return None
        return lambda: self.audit.record(uid or None, "system.code_runtime_subprocess", "system", None, "Code nodes", runtime="subprocess")

    def email_quota(self, uid: str) -> Optional[Callable[[int], None]]:
        if self.quota is None:
            return None
        return lambda n: take_email_quota(self.quota, uid, n)

    def _expand(self, uid: str, wid: Optional[str], wf: dict) -> tuple[dict, Optional[list]]:
        if wf.get("source"):
            return wf, None
        raw_load = self.workflow_loader(uid)
        def load(ref):
            raw = raw_load(ref)
            return dataset_nodes.strip_runtime_scope(raw) if raw is not None else None
        wf = dataset_nodes.strip_runtime_scope(wf)
        try:
            wf = agents.snapshot(subgraphs.expand(wf, load, wid), load, wid, self._version_of)
        except ValidationError as e:
            return wf, e.errors
        return agents.expand(wf), None

    def workflow_loader(self, uid: str):
        def load(ref: str) -> Optional[dict]:
            if self.access is not None:
                row = self.workflows.get(ref) if self.access.may(ref, uid) else None
            else:
                row = self.workflows.get_owned(ref, uid)
            return json.loads(row.data or "{}") if row else None
        return load

    def _version_of(self, wid, wf: dict) -> Optional[int]:
        if not wid or self.versions is None:
            return None
        v = self.versions.latest(wid)
        return v.version if v and same_content(json.loads(v.data or "{}"), wf) else None

    def _readable_run(self, rid, uid: str) -> Run: return run_history.readable_run(self, rid, uid)
    def checkpoints(self, rid: str, uid: str) -> dict: return run_history.checkpoints(self, rid, uid)
    def _plan_fork(self, uid: str, fork, steps: Optional[int], until: Optional[str]) -> RunPlan: return run_waits.plan_fork(self, uid, fork, steps, until)
    def waiting_run(self, rid: str, uid: str) -> Run: return run_waits.waiting_run(self, rid, uid)
    def expire_if_stale(self, r: Run) -> bool: return run_waits.expire_if_stale(self, r)
    @staticmethod
    def _is_stale(r: Run, now: float | None = None) -> bool: return run_waits.is_stale(r, now)
    def _close_waiting(self, r: Run, ev: dict, status: str, uid: str) -> None: run_waits.close_waiting(self, r, ev, status, uid)
    def _expire(self, r: Run) -> None: self._close_waiting(r, {"type": "run_expired", "ts": time.time(), "ttl_s": config.wait_ttl()}, "expired", r.owner or "")
    def expire_waiting(self) -> int: return run_waits.expire_waiting(self)

    def plan_resume(self, uid: str, rid: str, response, via_channel: bool = False, steps: Optional[int] = None, until: Optional[str] = None,
                    child: Optional[dict] = None, node: Optional[str] = None, wave: bool = False, allow_form: bool = False) -> RunPlan:
        return run_waits.plan_resume(self, uid, rid, response, via_channel=via_channel, steps=steps, until=until,
                                     child=child, node=node, wave=wave, allow_form=allow_form)

    def _plan_paused(self, r: Run, uid: str, steps: Optional[int], until: Optional[str] = None) -> RunPlan: return run_waits.plan_paused(self, r, uid, steps, until)
    def plan_recover(self, r: Run, fence: Optional[int] = None, attempt: int = 2) -> RunPlan: return run_waits.plan_recover(self, r, fence, attempt)

    def recovery_job(self, r: Run) -> dict:
        test = self.tests().test_job(r.id) if r.source == "test" and self.tests else None
        return {"run_id": r.id, "workflow_id": r.workflow_id, "owner": r.owner, "input": json.loads(r.input or "{}"), "source": r.source,
                "callback_url": r.callback_url, "token_id": r.callback_token_id, "recovered": True, "attempt": (r.lease_gen or 0) + 1,
                **({"test": test} if test is not None else {}), **({"version": r.workflow_version} if r.source == "test" and r.workflow_version else {})}

    @staticmethod
    def interruptions(r: Run) -> int:
        resumes = sum(1 for e in json.loads(r.events or "[]") if isinstance(e, dict) and e.get("type") == "run_resumed")
        return max(0, (r.lease_gen or 0) - resumes)

    def interrupted(self, r: Run, attempts: int) -> None:
        err = AppError("RUN_INTERRUPTED", attempts=attempts).to_dict()
        self.record(r.id, r.workflow_id, json.loads(r.input or "{}"), json.loads(r.events or "[]") + [error_event(err, ts=time.time())], None, "error",
                    r.started, r.owner or "", source=r.source or "api", version=r.workflow_version)

    def pending(self, uid: str) -> list[dict]: return run_waits.pending_runs(self, uid)
    def cancel_waiting(self, rid: str, uid: str) -> None: self._close_waiting(self.waiting_run(rid, uid), {"type": "run_cancelled", "ts": time.time(), "reason": "api"}, "cancelled", uid)
    def watch_history(self, wid: str, uid: str, rid: str | None = None) -> bool: return run_history.watch_history(self, wid, uid, rid)
    def history_changed(self, wid: str | None, rid: str) -> None: run_history.history_changed(self, wid, rid)
    def history(self, wid: str, uid: str, tests: bool = False) -> list[dict]: return run_history.history(self, wid, uid, tests)
    def run_detail(self, rid: str, uid: str) -> dict: return self.row(self._readable_run(rid, uid), uid)
    def row(self, r: Run, uid: str, chat: Optional[dict] = None) -> dict: return run_history.serialize_run(self, r, uid, chat)
    def links(self, r: Run, uid: str) -> dict: return run_history.run_links(self, r, uid)

    def record(self, rid, wid, inp, events, final, status, t0, uid: str = "", checkpoint: dict | None = None, source: str = "ui",
               version: Optional[int] = None, span=None, trace_parent: Optional[dict] = None, trace_events: Optional[list] = None,
               fence: Optional[int] = None) -> dict:
        return run_history.record_run(self, rid, wid, inp, events, final, status, t0, uid=uid, checkpoint=checkpoint, source=source,
                                      version=version, span=span, trace_parent=trace_parent, trace_events=trace_events, fence=fence)

    async def _save_progress(self, rid, events, ev, plan, span) -> None: await run_history.save_progress(self, rid, events, ev, plan, span)
    def _save_live_history(self, rid, plan, events, started, uid) -> None: run_history.save_live_history(self, rid, plan, events, started, uid)
    def browser_principal(self, rid, plan, uid): return run_execution.browser_principal(self, rid, plan, uid)
    async def execute(self, plan: RunPlan, send: Callable[[dict], Awaitable[bool]], listen: Callable[[], Awaitable[str]], uid: str = "") -> str: return await run_execution.execute_run(self, plan, send, listen, uid)
    async def settled(self, rid: str, source: Optional[str] = None) -> None: await write_in_thread(self._settle, rid, source)
    def _note_chat(self, rid: str) -> None: run_execution.note_chat(self, rid)
    def _settle(self, rid: str, source: Optional[str]) -> None: run_execution.settle_run(self, rid, source)
    def _bind_dataset(self, rid: str, plan: RunPlan, uid: str) -> None: run_execution.bind_dataset(self, rid, plan, uid)
    def _bind_storage(self, rid: str, plan: RunPlan, uid: str) -> None: run_execution.bind_storage(self, rid, plan, uid)
    async def _execute(self, rid, plan, send, listen, uid, otel=None) -> str: return await run_execution.run_segment(self, rid, plan, send, listen, uid, otel)
    def _guard(self, rid: str, fence: Optional[int]): return run_execution.lease_guard(self, rid, fence)
    def _fenced(self, rid, span, plan, uid, t0) -> str: return run_execution.fenced_run(self, rid, span, plan, t0)
