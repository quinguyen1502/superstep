"""Async run execution loop, port bindings, settlement, and worker lease fencing."""
import asyncio, contextvars, json, threading, time, uuid
from typing import Awaitable, Callable, Optional
from ..core import config
from ..core.errors import AppError
from ..core.logging import bind_trace, get_logger, run_context
from ..engine import dataset_nodes, storage_files, subgraphs
from ..engine.effects import Effects
from ..engine.errors import ValidationError
from ..engine.limits import cap_event, safe_error
from ..engine.runtime import resume_nodes
from ..models import Run
from ..repositories import StaleLease
from .run_plan import CANCEL_API, DEFAULT_EVENTS, FENCED, RunLedger, RunPlan, dumps, error_event, normalise_event, write_in_thread

log = get_logger("runs")


def child_starter(svc, rid: str, plan: RunPlan, uid: str):
    """ports.start_child of one run: insert the child (once per call key) and queue it."""
    def start(key: str, wf: dict, version: Optional[int], inp: dict, meta: dict) -> str:
        from ..engine import browser_recipes
        browser_recipes.validate_input(wf, inp)
        if svc.jobs is None:
            raise RuntimeError("workflow tools need the job queue")
        found = svc.runs.child_of(rid, key)
        if found is not None:
            return found.id
        if browser_recipes.parsed(wf) is not None and svc.browser is not None and (
            getattr(getattr(plan.ports, "browser", None), "lost", False) or svc.browser.repo.has_history(rid, uncertain=True)
        ):
            raise AppError("BROWSER_RUNTIME_UNAVAILABLE")
        depth, r = 1, svc.runs.get(rid)
        while r is not None and r.parent_run_id:
            depth += 1
            r = svc.runs.get(r.parent_run_id)
        if depth > subgraphs.MAX_DEPTH:
            raise AppError("WORKFLOW_TOOL_TOO_DEEP", max=subgraphs.MAX_DEPTH)
        if plan.workflow.get(dataset_nodes.DRY_RUN):
            wf = {**wf, dataset_nodes.DRY_RUN: True}
        child = svc.runs.add_child(Run(id=uuid.uuid4().hex[:10], workflow_id=meta.get("workflow_id") or "adhoc", input=dumps(inp), events="[]",
                                       status="queued", started=time.time(), owner=uid or None, source="tool", workflow_version=version,
                                       parent_run_id=rid, parent_step=key, checkpoint=dumps({"kind": "child", "workflow": wf})))
        if child.status == "queued":
            svc.jobs().enqueue({"run_id": child.id, "workflow_id": child.workflow_id, "owner": uid, "input": inp, "source": "tool"})
        return child.id
    return start


def browser_principal(svc, rid, plan, uid):
    from .browser_session_service import digest
    from ..repositories.chat_sessions import ChatSessionRepository
    from ..repositories.chat_messages import ChatMessageRepository
    row = svc.runs.get(rid)
    top = svc.top_run(row) if row is not None else None
    source_id = top.id if top is not None else rid
    source = top.source if top is not None else plan.source
    session = ChatSessionRepository(svc.runs.db).for_run(source_id)
    if session is not None:
        if session.external_user:
            return "app:" + digest([session.trigger_id, session.app_key_id, session.external_user])[:48]
        if session.owner:
            return "user:" + session.owner
        return "visitor:" + digest([session.trigger_id, session.visitor, session.id])[:48]
    message = ChatMessageRepository(svc.runs.db).by_run(source_id)
    if message is not None:
        return "channel:" + digest([message.channel_id, message.team, message.sender])[:48]
    if source == "chat":
        return "chat:" + digest(source_id)[:48]  # never upgrade an unknown chat actor to resource owner
    return "user:" + ((top.owner if top is not None else None) or (plan.previous.owner if plan.previous else None) or uid)


def bind_browser_session(svc, rid: str, plan: RunPlan, uid: str):
    stored = svc.runs.get(rid)
    resource = svc.run_resources(stored, uid) if stored is not None else svc.resources_of(plan.workflow_id, uid)
    org = svc.policy.org_allowed(uid) if svc.policy else True
    run_generation = plan.fence if plan.fence is not None else (stored.lease_gen if stored is not None else 0)
    plan.browser_lease = run_generation + 1

    def browser_guard():
        current = svc.runs.lease_gen(rid)
        if current is not None and current != run_generation or current is None and run_generation != 0:
            raise StaleLease(rid)
        if plan.workflow_id and plan.workflow_id != "adhoc" and svc.workflows.get(plan.workflow_id) is None:
            raise AppError("WORKFLOW_NOT_FOUND")

    from ..repositories.chat_sessions import ChatSessionRepository
    top = svc.top_run(stored) if stored is not None else None
    source_id = top.id if top is not None else rid
    chat = ChatSessionRepository(svc.runs.db).for_run(source_id)
    return svc.browser.bind(
        resource, svc.browser_principal(rid, plan, uid), rid, plan.browser_lease,
        guard=browser_guard, cancelled=plan.ports.cancelled, org_allowed=org,
        allow_resume=bool(plan.previous is not None and plan.previous.status == "waiting" and not plan.recovered),
        forked_from=(plan.forked or {}).get("run_id"),
        conversation_id=chat.id if chat is not None else None,
    )


def bind_dataset(svc, rid: str, plan: RunPlan, uid: str) -> None:
    if svc.dataset_runtime is None or plan.ports is None:
        return
    if plan.steps is not None or plan.until or plan.forked:
        plan.workflow = {**plan.workflow, dataset_nodes.DRY_RUN: True}
    if not dataset_nodes.bindings(plan.workflow):
        return
    source = plan.source
    if source == "tool":
        run = svc.runs.get(rid)
        if run is not None:
            source = svc.top_run(run).source or "ui"
    demo = config.demo_mode()
    public = demo or source not in {"ui", "schedule", "test"}  # chat, public chat and the API trigger
    dry_run = bool(plan.ports.test or plan.ports.mock_models or plan.workflow.get(dataset_nodes.DRY_RUN))

    def call(binding, arguments, key):
        effective = binding.get(dataset_nodes.SCOPE) or plan.workflow_id
        return svc.dataset_runtime.execute(
            actor=uid, workflow_id=effective, root_workflow_id=plan.workflow_id, run_id=rid, fence=plan.fence,
            public=public, unsaved=plan.version is None, dry_run=dry_run, operation_id=key,
            binding=binding, arguments=arguments, demo=demo,
        )

    plan.ports.dataset_call = call


def bind_storage(svc, rid: str, plan: RunPlan, uid: str) -> None:
    if svc.storage_runtime is None or plan.ports is None:
        return
    source = plan.source
    if source == "tool":
        run = svc.runs.get(rid)
        if run is not None:
            source = svc.top_run(run).source or "ui"
    demo = config.demo_mode()
    dry_run = bool(plan.ports.test or plan.ports.mock_models or plan.steps is not None or plan.until or plan.forked)

    def read(binding: dict, file_id: str) -> dict:
        effective = binding.get(storage_files.SCOPE) or plan.workflow_id
        return svc.storage_runtime.read(
            actor=uid, workflow_id=effective, source=source, demo=demo,
            binding=binding, file_id=file_id,
        )

    def call(binding: dict, arguments: dict, key: str | None) -> dict:
        effective = binding.get(storage_files.SCOPE) or plan.workflow_id
        return svc.storage_runtime.execute(
            actor=uid, workflow_id=effective, source=source, demo=demo,
            dry_run=dry_run, run_id=rid, operation_id=key, binding=binding, arguments=arguments,
        )

    plan.ports.storage_read = read
    plan.ports.storage_call = call


def lease_guard(svc, rid: str, fence: Optional[int]):
    """Fencing check before every side-effect node of a queue job."""
    if fence is None:
        return None
    def check():
        if svc.runs.lease_gen(rid) != fence:
            raise StaleLease(rid)
    return check


def fenced_run(svc, rid, span, plan, t0) -> str:
    """Another worker claimed this run: stop without writing anything; close our trace segment as cancelled."""
    log.warning("run %s: lease generation %s is stale, this worker stops (another worker owns the run)", rid, plan.fence)
    try:
        svc.telemetry.end_run(span, {"id": rid, "status": "cancelled", "started": t0, "ended": time.time(), "source": plan.source},
                              {"error_count": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": None, "duration_ms": 0}, observe=False)
    except Exception:
        pass
    return "fenced"


def note_chat(svc, rid: str) -> None:
    """A chat run stayed waiting after one slot of a wave. Record the next question as its own turn."""
    try:
        svc.chat().on_settled(rid)
    except Exception:
        log.exception("noting the next question of chat run %s failed", rid)


def settle_run(svc, rid: str, source: Optional[str]) -> None:
    if source == "tool":  # a workflow tool's child run: its parent goes on
        try:
            r = svc.runs.get(rid)
            if r is not None and r.status == "waiting" and svc.under_test(r):  # nobody answers a person's question in a test run
                return svc._close_waiting(r, {"type": "run_cancelled", "ts": time.time(), "reason": "test"}, "cancelled", r.owner or "")
            svc.resume_parent(rid)
        except Exception:
            log.exception("resuming the parent of run %s failed", rid)
        return
    if source == "test":
        if svc.tests:
            try:
                svc.tests().on_settled(rid)
            except Exception:
                log.exception("recording test run %s failed", rid)
        return
    if source == "chat" and svc.chat:
        try:
            svc.chat().on_settled(rid)
        except Exception:
            log.exception("answering chat run %s failed", rid)
    if not svc.deliveries:
        return
    try:
        svc.deliveries().for_run(svc.runs.get(rid))
    except Exception:
        log.exception("queueing the callback of run %s failed", rid)


async def execute_run(svc, plan: RunPlan, send: Callable[[dict], Awaitable[bool]],
                      listen: Callable[[], Awaitable[str]], uid: str = "") -> str:
    """Stream events through `send`; resolve cancel/disconnect via `listen`; settle and clean up resources."""
    if plan.pending_wave:  # one slot of a wave was answered; the other waits are still open
        if plan.pending_event:
            await send(cap_event(plan.pending_event))  # the next question, not the one just answered
        if plan.pending_event and svc.chat is not None and plan.run_id:
            await write_in_thread(svc._note_chat, plan.run_id)  # the published page then shows that question
        await send({"type": "run_summary", "run_id": plan.run_id, "status": "waiting", "ts": time.time()})
        return "waiting"
    rid = plan.run_id or uuid.uuid4().hex[:10]
    await svc.bus.astart(rid, uid)  # registered so REST/other workers can cancel it
    status = None
    otel = svc.telemetry.scope()  # SQL and Redis spans of this run join its trace (STUDIO_OTEL_INSTRUMENT)
    with run_context(rid, plan.workflow_id):  # log lines of this run carry its run id (and trace id once known)
        try:
            status = await svc._execute(rid, plan, send, listen, uid, otel)
            if status != "fenced":
                await svc.settled(rid, plan.source)
            return status
        finally:
            otel.close()
            if svc.browser and status not in {"waiting", "paused"}:
                await write_in_thread(
                    svc.browser.close_run, rid,
                    plan.browser_lease if plan.browser_lease is not None else (plan.fence + 1 if plan.fence is not None else None),
                )
            if status != "fenced":
                if hasattr(svc.bus, "afinish"):
                    await svc.bus.afinish(rid)
                else:
                    await write_in_thread(svc.bus.finish, rid)  # a fenced worker leaves the new owner's entry alone


async def run_segment(svc, rid, plan, send, listen, uid, otel=None) -> str:
    t0 = time.time()
    events: list = []
    final = None
    status = "ok"
    connected = True
    bus = svc.bus
    checkpoint = None
    prev = plan.previous
    started = prev.started if prev else t0
    try:
        span = svc.telemetry.start_run({"id": rid, "workflow_id": plan.workflow_id, "owner": uid, "started": t0,
                                        "segment": "recovered" if plan.recovered or plan.fence and plan.attempt > 1 else "resumed"}, plan.trace_parent,
                                       links=[plan.trace_parent] if plan.trace_parent and (plan.recovered or plan.attempt > 1) else None,
                                       request=plan.request_span)
        if otel is not None:
            otel.enter(span)
    except Exception:
        span = None  # tracing must never fail a run
    bind_trace(span.ids["trace_id"] if span is not None else (plan.trace_parent or {}).get("trace_id"))
    if prev:
        events.extend(json.loads(prev.events or "[]"))  # resumed: one run, one event log
    q: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    cancel = threading.Event()

    def put(x):
        try:
            loop.call_soon_threadsafe(q.put_nowait, x)
        except RuntimeError:
            pass  # loop closed after client went away

    if plan.ports is not None:  # a Code node's sandbox is killed when the run is cancelled or times out
        plan.ports.cancelled = lambda: cancel.is_set() or bus.is_cancelled(rid)
        if svc.browser and config.browser_runtime_enabled():
            plan.ports.browser = await asyncio.to_thread(bind_browser_session, svc, rid, plan, uid)
        plan.ports.start_child = svc._child_starter(rid, plan, uid)  # workflow tools
        svc._bind_dataset(rid, plan, uid)
        svc._bind_storage(rid, plan, uid)
    plan.effects = Effects(rid, plan.attempt, ledger=RunLedger(svc.ledger, rid, plan.fence) if svc.ledger is not None else None,
                           guard=svc._guard(rid, plan.fence))

    def worker():
        g = None
        try:
            g = plan.events()
            for ev in g:
                if cancel.is_set():
                    break  # cooperative cancel between steps
                if bus.is_cancelled(rid):
                    put(CANCEL_API)
                    break  # cancel requested via REST / another worker
                put(ev)
        except StaleLease:
            put(FENCED)
        except ValidationError as e:
            put(error_event(AppError("WORKFLOW_INVALID", details=e.errors).to_dict()))
        except AppError as e:
            put(error_event(e.to_dict()))
        except Exception as e:
            put(error_event({"code": "RUN_FAILED", "message": safe_error(e)}))
        finally:
            if g is not None:
                try:
                    g.close()  # stops LangGraph stream / kills import subprocess
                except Exception:
                    pass
            put(None)

    async def emit(ev):
        nonlocal connected
        if ev.get("type") != "node_token":
            events.append(ev)  # live LLM text is not part of the stored event log
        if span is not None and ev.get("type") in ("node_finished", "error"):
            try:
                svc.telemetry.node(span, ev)  # live span
            except Exception:
                pass
        if ev.get("type") in ("node_finished", "error"):
            try:
                svc.telemetry.model_event(ev, plan.workflow_id)  # per-model metrics
            except Exception:
                pass
        if plan.source == "chat" and not plan.checkpointing and ev.get("type") in ("run_started", "run_resumed", "run_recovered", "node_started", "node_finished"):
            await write_in_thread(svc._save_live_history, rid, plan, events, started, uid)
        try:
            await bus.apublish(rid, ev)
        except Exception:
            pass  # fan-out is best effort; the socket and history stay authoritative
        if connected:
            connected = await send(cap_event(ev))

    try:
        if plan.recovered:
            first = {"type": "run_recovered", "run_id": rid, "ts": t0, "node": plan.resume["node"], "nodes": resume_nodes(plan.resume), "attempt": plan.attempt}
        elif prev:
            first = {"type": "run_resumed", "run_id": rid, "ts": t0, "node": plan.resume["node"], "nodes": resume_nodes(plan.resume),
                     **({"response": plan.resume["value"]} if "value" in plan.resume else {}),
                     **({"by": plan.resumed_by} if plan.resumed_by else {})}
        else:
            first = {"type": "run_started", "run_id": rid, "ts": t0, **({"forked_from": plan.forked} if plan.forked else {})}
        await emit(first)
        if plan.checkpointing:
            await svc._save_progress(rid, events, plan.resume or {}, plan, span)
        deadline = time.time() + config.run_timeout()
        listener = asyncio.create_task(listen())
        ended = None

        async def handle_event(ev):
            nonlocal final, status, checkpoint
            if ev is CANCEL_API:
                return "api"
            if ev is FENCED:
                return "fenced"
            if ev.get("type") == "_checkpoint":
                if plan.checkpointing:
                    try:
                        await svc._save_progress(rid, events, ev, plan, span)
                    except StaleLease:
                        return "fenced"
                return None
            if ev.get("type", "").startswith("_"):
                return None
            ev = normalise_event(ev)
            ev["ts"] = time.time()
            if ev["type"] == "run_finished":
                final = ev.get("state")
            if ev["type"] == "error":
                status = "error"
            if ev["type"] in ("run_waiting", "run_paused"):
                status = "waiting" if ev["type"] == "run_waiting" else "paused"
                checkpoint = {**ev.pop("checkpoint"), "workflow": plan.workflow, **({"wait": ev["wait"]} if ev.get("wait") else {})}
            await emit(ev)
            return None

        use_async = not plan.imported and "events" not in plan.__dict__ and type(plan).events is DEFAULT_EVENTS
        if use_async:
            agen = plan.aevents()
            next_ev: Optional[asyncio.Task] = None
            try:
                next_ev = asyncio.create_task(agen.__anext__())
                while True:
                    rem = deadline - time.time()
                    if rem <= 0:
                        ended = "timeout"; cancel.set(); break
                    done, _ = await asyncio.wait({next_ev, listener}, timeout=min(0.25, rem), return_when=asyncio.FIRST_COMPLETED)
                    if listener in done:
                        ended = listener.result()
                        connected = connected and ended == "cancelled"
                        cancel.set(); break
                    if next_ev in done:
                        try:
                            ev = next_ev.result()
                        except StopAsyncIteration:
                            next_ev = None; break
                        except StaleLease:
                            ended = "fenced"; cancel.set(); break
                        except ValidationError as e:
                            await handle_event(error_event(AppError("WORKFLOW_INVALID", details=e.errors).to_dict()))
                            break
                        except AppError as e:
                            await handle_event(error_event(e.to_dict()))
                            break
                        except Exception as e:
                            await handle_event(error_event({"code": "RUN_FAILED", "message": safe_error(e)}))
                            break
                        if await bus.ais_cancelled(rid):
                            ended = "api"; cancel.set(); break
                        res = await handle_event(ev)
                        if res is not None:
                            ended = res; cancel.set(); break
                        next_ev = asyncio.create_task(agen.__anext__())
                    else:
                        if time.time() >= deadline:
                            ended = "timeout"; cancel.set(); break
                        if await bus.ais_cancelled(rid):
                            ended = "api"; cancel.set(); break
            finally:
                if next_ev is not None and not next_ev.done():
                    next_ev.cancel()
                    try: await next_ev
                    except BaseException: pass
                try: await agen.aclose()
                except Exception: pass
        else:
            threading.Thread(target=contextvars.copy_context().run, args=(worker,), daemon=True).start()
            while True:
                get = asyncio.ensure_future(q.get())
                done, _ = await asyncio.wait({get, listener}, timeout=max(0.0, deadline - time.time()), return_when=asyncio.FIRST_COMPLETED)
                if get in done:
                    ev = get.result()
                    if ev is None:
                        break
                    res = await handle_event(ev)
                    if res is not None:
                        ended = res; cancel.set(); break
                    continue
                get.cancel()
                if listener in done:
                    ended = listener.result()
                    connected = connected and ended == "cancelled"
                else:
                    ended = "timeout"
                cancel.set()
                break
        if not listener.done():
            listener.cancel()
            try: await listener
            except BaseException: pass
        elif not listener.cancelled():
            try: listener.result()
            except BaseException: pass
        if ended == "fenced":
            return svc._fenced(rid, span, plan, uid, t0)
        if ended in ("cancelled", "disconnected", "api"):
            status = "cancelled"
            reason = {"cancelled": "client", "disconnected": "disconnect"}.get(ended, "api")
            await emit({"type": "run_cancelled", "ts": time.time(), "reason": reason})
        elif ended == "timeout":
            status = "timeout"
            await emit(error_event(AppError("RUN_TIMEOUT", seconds=f"{config.run_timeout():g}").to_dict(), status="timeout", ts=time.time()))
    except asyncio.CancelledError:
        cancel.set()
        status = "cancelled"
        events.append({"type": "run_cancelled", "ts": time.time(), "reason": "disconnect"})
        def keep():
            try:
                svc.record(rid, plan.workflow_id, plan.input, events, final, status, started, uid, None, plan.source, plan.version, span, fence=plan.fence)
            except StaleLease:
                svc._fenced(rid, span, plan, uid, t0)
        try:
            await write_in_thread(keep)
        except asyncio.CancelledError:
            pass
        raise
    try:
        summary = await write_in_thread(svc.record, rid, plan.workflow_id, plan.input, events, final, status, started, uid, checkpoint,
                                        plan.source, plan.version, span, fence=plan.fence)
    except StaleLease:
        return svc._fenced(rid, span, plan, uid, t0)
    child_ids = []
    if checkpoint and (checkpoint.get("wait") or {}).get("kind") == "child":
        child_ids.append(checkpoint["wait"]["run_id"])
    for w in (checkpoint or {}).get("waits") or []:
        if isinstance(w, dict) and w.get("kind") == "child" and w.get("run_id"):
            child_ids.append(w["run_id"])
    for cid in child_ids:
        await write_in_thread(svc.resume_parent, cid)
    if connected:
        await send({"type": "run_summary", "run_id": rid, "status": status, "ts": time.time(), **summary})
    return status
