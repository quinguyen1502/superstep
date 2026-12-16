"""Concurrency, pooled HTTP, non-blocking JobQueue, and DB/threadpool tuning tests."""
import asyncio
import socket
import threading
import time
import uuid

import fakeredis
import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from langgraph.errors import NodeTimeoutError

from app.core import config, net
from app.core.errors import AppError
from app.engine import node_policy, nodes, providers, providers_async, runtime
from app.main import app, create_app
from app.models.database import make_engine
from app.services import job_queue, redis_async, run_execution, run_plan, run_service
from app.services.job_queue import InMemoryJobQueue, RedisJobQueue
from app.services.run_bus import InMemoryRunBus, RedisRunBus


def _simple_http_wf(url: str = "https://93.184.216.34/api") -> dict:
    return {
        "name": "Async HTTP",
        "state": [{"name": "out", "type": "object"}],
        "nodes": [
            {"id": "s", "type": "start", "position": {"x": 0, "y": 0}, "data": {}},
            {"id": "h", "type": "tool", "position": {"x": 100, "y": 0}, "data": {
                "mode": "http", "method": "GET", "url": url, "body": "", "output_field": "out",
            }},
            {"id": "e", "type": "end", "position": {"x": 200, "y": 0}, "data": {}},
        ],
        "edges": [
            {"id": "1", "source": "s", "target": "h"},
            {"id": "2", "source": "h", "target": "e"},
        ],
    }


def _simple_llm_wf() -> dict:
    return {
        "name": "Async LLM",
        "state": [{"name": "message", "type": "string"}, {"name": "reply", "type": "string"}],
        "nodes": [
            {"id": "s", "type": "start", "position": {"x": 0, "y": 0}, "data": {}},
            {"id": "l", "type": "llm", "position": {"x": 100, "y": 0}, "data": {
                "prompt": "Hi {{state.message}}", "model": "gpt-4o-mini", "output_field": "reply",
            }},
            {"id": "e", "type": "end", "position": {"x": 200, "y": 0}, "data": {}},
        ],
        "edges": [
            {"id": "1", "source": "s", "target": "l"},
            {"id": "2", "source": "l", "target": "e"},
        ],
    }


def test_concurrent_async_runs_scale_without_worker_threads(monkeypatch):
    monkeypatch.setattr(nodes, "public_address", lambda url, *a, **kw: (url, "93.184.216.34"))
    monkeypatch.setattr(nodes, "pinned_request", lambda url, ip: (url, {}, {}))

    spawned_run_workers = []
    orig_thread = run_execution.threading.Thread

    def spy_thread(*args, **kwargs):
        if any(getattr(a, "__name__", "") == "worker" for a in (kwargs.get("args") or ())):
            spawned_run_workers.append((args, kwargs))
        return orig_thread(*args, **kwargs)

    monkeypatch.setattr(run_execution.threading, "Thread", spy_thread)

    class SlowAsyncClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        def build_request(self, method, url, **kw):
            return httpx.Request(method, url)

        async def send(self, req, **kw):
            await asyncio.sleep(0.25)
            return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(nodes.httpx, "AsyncClient", SlowAsyncClient)

    async def drive():
        bus = InMemoryRunBus()
        svc = run_service.RunService(workflows=None, runs=None, bus=bus)
        wf = _simple_http_wf()

        async def noop_record(*a, **kw):
            return {}

        svc.record = lambda *a, **kw: {}
        svc.settled = noop_record

        async def one():
            plan = run_plan.RunPlan(workflow_id=None, workflow=wf, input={})
            events = []

            async def send(ev):
                events.append(ev)
                return True

            async def listen():
                await asyncio.Event().wait()
                return "disconnected"

            status = await svc.execute(plan, send, listen, "u1")
            assert status == "ok"
            assert any(ev["type"] == "run_finished" and ev["state"]["out"] == {"ok": True} for ev in events)

        t0 = time.monotonic()
        await asyncio.gather(*(one() for _ in range(16)))
        return time.monotonic() - t0

    elapsed = asyncio.run(drive())
    assert spawned_run_workers == [], "async runs must not spawn worker threads in run_execution"
    assert elapsed < 1.5, f"16 concurrent 0.25s runs serialized instead of running concurrently ({elapsed:.2f}s)"


def test_api_cancel_aborts_in_flight_async_run(monkeypatch):
    monkeypatch.setattr(nodes, "public_address", lambda url, *a, **kw: (url, "93.184.216.34"))
    monkeypatch.setattr(nodes, "pinned_request", lambda url, ip: (url, {}, {}))

    class HangingAsyncClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        def build_request(self, method, url, **kw):
            return httpx.Request(method, url)

        async def send(self, req, **kw):
            await asyncio.sleep(5.0)
            return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(nodes.httpx, "AsyncClient", HangingAsyncClient)

    async def drive():
        bus = InMemoryRunBus()
        svc = run_service.RunService(workflows=None, runs=None, bus=bus)
        svc.record = lambda *a, **kw: {}

        async def noop_settled(*a, **kw):
            return None

        svc.settled = noop_settled
        plan = run_plan.RunPlan(workflow_id=None, workflow=_simple_http_wf(), input={}, run_id="cancel-me")
        events = []

        async def send(ev):
            events.append(ev)
            return True

        async def listen():
            await asyncio.sleep(0.08)
            bus.request_cancel("cancel-me")
            await asyncio.Event().wait()
            return "disconnected"

        t0 = time.monotonic()
        status = await svc.execute(plan, send, listen, "u1")
        return status, events, time.monotonic() - t0

    status, events, elapsed = asyncio.run(drive())
    assert status == "cancelled"
    assert elapsed < 1.5
    assert any(ev["type"] == "run_cancelled" and ev["reason"] == "api" for ev in events)


def test_async_node_limit_raises_timeout_without_threads(monkeypatch):
    async def slow_node(_state):
        await asyncio.sleep(2.0)
        return {"ok": True}

    wrapped = node_policy.alimit(slow_node, 0.05, "slow")
    with pytest.raises(NodeTimeoutError):
        asyncio.run(wrapped({}))


def test_in_memory_job_queue_adequeue_cross_thread_and_timeout():
    q = InMemoryJobQueue()

    async def drive():
        assert await q.adequeue(0.03) is None

        def delayed_push():
            time.sleep(0.04)
            q.enqueue({"run_id": "r1"})

        t = threading.Thread(target=delayed_push, daemon=True)
        t.start()
        got = await q.adequeue(1.0)
        t.join(timeout=1.0)
        assert got is not None and got["run_id"] == "r1"

    asyncio.run(drive())


def test_redis_job_queue_adequeue_fallback_and_native(monkeypatch):
    fake = fakeredis.FakeRedis(decode_responses=True)
    jq = RedisJobQueue("redis://unused", client=fake, worker_id="w1")
    jq.enqueue({"run_id": "r-sync"})
    got = asyncio.run(jq.adequeue(1.0))
    assert got is not None and got["run_id"] == "r-sync"
    jq.ack(got)

    class FakeAsyncRedis:
        def __init__(self):
            self.sets = []

        async def blmove(self, src, dst, timeout, src_dir, dst_dir):
            return '{"run_id": "r-async"}'

        async def set(self, key, val, ex=None):
            self.sets.append((key, val, ex))

    fake_async = FakeAsyncRedis()
    monkeypatch.setattr(redis_async, "async_redis", lambda url, socket_timeout=2.0: fake_async)
    jq_native = RedisJobQueue.__new__(RedisJobQueue)
    jq_native.url = "redis://localhost:6379/0"
    jq_native.r = fake
    jq_native.worker_id = "w2"
    jq_native.processing = job_queue.PROCESSING_PREFIX + "w2"
    jq_native._visibility = 30
    jq_native._suspects = set()

    got_native = asyncio.run(jq_native.adequeue(1.0))
    assert got_native is not None and got_native["run_id"] == "r-async"
    assert len(fake_async.sets) == 1


def test_config_sqlite_wal_and_postgres_pool_options(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_THREAD_POOL_SIZE", "96")
    monkeypatch.setenv("STUDIO_DB_POOL_SIZE", "16")
    monkeypatch.setenv("STUDIO_DB_MAX_OVERFLOW", "24")
    monkeypatch.setenv("STUDIO_DB_POOL_TIMEOUT", "45")
    monkeypatch.setenv("STUDIO_DB_POOL_RECYCLE", "900")
    assert config.thread_pool_size() == 96
    assert config.db_pool_size() == 16
    assert config.db_max_overflow() == 24
    assert config.db_pool_timeout() == 45
    assert config.db_pool_recycle() == 900

    db_file = tmp_path / "wal.db"
    eng = make_engine(f"sqlite:///{db_file}")
    with eng.connect() as conn:
        journal = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
        sync_mode = conn.exec_driver_sql("PRAGMA synchronous").scalar()
    eng.dispose()
    assert str(journal).lower() == "wal"
    assert int(sync_mode) == 1  # NORMAL

    captured = {}

    def spy_create_engine(url, **kw):
        captured["url"] = url
        captured["kw"] = kw
        return object()

    import app.models.database as db_mod
    monkeypatch.setattr(db_mod, "create_engine", spy_create_engine)
    make_engine("postgresql://studio:studio@localhost:5432/studio")
    assert captured["kw"]["pool_size"] == 16
    assert captured["kw"]["max_overflow"] == 24
    assert captured["kw"]["pool_timeout"] == 45
    assert captured["kw"]["pool_recycle"] == 900


def test_pooled_http_clients_and_monkeypatch_preservation(monkeypatch):
    with respx.mock:
        route = respx.post("https://api.example.test/v1/chat/completions").respond(
            json={"choices": [{"message": {"content": "pooled"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}},
        )
        assert providers.request("openai", "POST", "https://api.example.test/v1/chat/completions", {}, {})["choices"][0]["message"]["content"] == "pooled"

        async def run_async_reqs():
            c1 = providers_async._pooled_async_client()
            c2 = providers_async._pooled_async_client()
            assert c1 is c2
            res = await providers_async.arequest("openai", "POST", "https://api.example.test/v1/chat/completions", {}, {})
            assert res["choices"][0]["message"]["content"] == "pooled"

        asyncio.run(run_async_reqs())
        assert route.call_count == 2

    monkeypatch.setattr(nodes, "call_llm", lambda prompt, model, cred=None, *a, **kw: f"patched:{prompt}")

    async def collect():
        return [ev async for ev in runtime.arun_stream(_simple_llm_wf(), {"message": "world"})]

    evs = asyncio.run(collect())
    fin = [e for e in evs if e["type"] == "run_finished"][0]
    assert fin["state"]["reply"] == "patched:Hi world"

    c = TestClient(app)
    r = c.post("/api/auth/register", json={"email": f"ws{uuid.uuid4().hex[:6]}@example.com", "password": "secret12"})
    tok = r.json()["data"]["token"]
    with c.websocket_connect(f"/ws/run?token={tok}") as ws:
        ws.send_json({"workflow": _simple_llm_wf(), "input": {"message": "ping"}})
        ws_evs = []
        while ws_evs[-1:] == [] or ws_evs[-1]["type"] not in ("run_summary", "error"):
            ws_evs.append(ws.receive_json())
    assert ws_evs[-1]["status"] == "ok"


def test_http_tool_pooled_clients_reuse_and_isolate_sni(monkeypatch):
    monkeypatch.setattr(config, "http_tool_allow_private", lambda: True)
    nodes._sync_http_pools.clear()

    sc_http = nodes._pooled_http_client("")
    sc_http_2 = nodes._pooled_http_client("")
    sc_a = nodes._pooled_http_client("a.example.com")
    sc_b = nodes._pooled_http_client("b.example.com")
    assert sc_http is sc_http_2
    assert sc_http is not sc_a
    assert sc_a is not sc_b

    async def run_pool_checks():
        ac_http = nodes._pooled_async_http_client("")
        ac_http_2 = nodes._pooled_async_http_client("")
        ac_a = nodes._pooled_async_http_client("a.example.com")
        ac_b = nodes._pooled_async_http_client("b.example.com")
        assert ac_http is ac_http_2
        assert ac_http is not ac_a
        assert ac_a is not ac_b

        with respx.mock:
            route = respx.get("http://93.184.216.34/api").respond(json={"pooled": True})
            out1 = await nodes.ahttp_send("h1", "GET", "http://93.184.216.34/api", "", {})
            out2 = await nodes.ahttp_send("h1", "GET", "http://93.184.216.34/api", "", {})
            assert out1 == {"pooled": True}
            assert out2 == {"pooled": True}
            assert route.call_count == 2
            assert nodes._pooled_async_http_client("") is ac_http

    asyncio.run(run_pool_checks())


def test_public_address_literal_ip_fast_path(monkeypatch):
    def fail_dns(*a, **kw):
        raise AssertionError("socket.getaddrinfo must not be called for literal IP URLs")

    monkeypatch.setattr(socket, "getaddrinfo", fail_dns)

    with pytest.raises(AppError) as exc:
        net.public_address("http://127.0.0.1/x", allow_private=False, code="HTTP_TOOL_URL_BLOCKED", node="h1")
    assert exc.value.code == "HTTP_TOOL_URL_BLOCKED"

    assert net.public_address("http://127.0.0.1/x", allow_private=True) == ("http://127.0.0.1/x", "127.0.0.1")
    assert net.public_address("http://93.184.216.34/x", allow_private=False) == ("http://93.184.216.34/x", "93.184.216.34")


def test_run_bus_afinish_memory_and_redis():
    mem = InMemoryRunBus()
    mem.start("r1", "u1")
    mem.request_cancel("r1")
    assert mem.owner("r1") == "u1" and mem.is_cancelled("r1")
    asyncio.run(mem.afinish("r1"))
    assert mem.owner("r1") is None and not mem.is_cancelled("r1")

    fake = fakeredis.FakeRedis(decode_responses=True)
    rb = RedisRunBus("redis://unused", client=fake)
    rb.start("r2", "u2")
    rb.request_cancel("r2")
    assert rb.owner("r2") == "u2" and rb.is_cancelled("r2")
    asyncio.run(rb.afinish("r2"))
    assert rb.owner("r2") is None and not rb.is_cancelled("r2")


def test_lifespan_configures_asyncio_default_executor(monkeypatch):
    monkeypatch.setenv("STUDIO_THREAD_POOL_SIZE", "72")
    test_app = create_app()

    @test_app.get("/api/_bench_executor_probe")
    async def _probe():
        loop = asyncio.get_running_loop()
        ex = getattr(loop, "_default_executor", None)
        return {"max_workers": getattr(ex, "_max_workers", 0)}

    with TestClient(test_app) as client:
        r = client.get("/api/_bench_executor_probe")
        assert r.status_code == 200
        assert r.json()["data"]["max_workers"] >= 72
