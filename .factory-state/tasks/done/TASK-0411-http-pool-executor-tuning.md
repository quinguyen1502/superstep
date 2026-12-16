# Task

## Metadata

- Project: superstep
- Task ID: TASK-0411
- Title: Tune HTTP tool SNI connection pooling, literal-IP SSRF fast path, asyncio executor sizing, and zero-hop in-memory run bus cleanup
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-16
- Updated: 2026-12-16
- Requirement IDs: REQ-0107
- Depends On: TASK-0410
- Priority: P1
- Size: S

## Objective

Eliminate the per-call `httpx.Client` / `httpx.AsyncClient` and `SSLContext` creation overhead in HTTP Tool nodes, skip `socket.getaddrinfo` thread hops for literal IP URLs, size `asyncio`'s default executor to `STUDIO_THREAD_POOL_SIZE`, and remove unnecessary threadpool hops when cleaning up `InMemoryRunBus` entries.

## Acceptance Criteria

- `backend/app/engine/nodes.py` caches a shared `ssl.SSLContext` and pools sync/async `httpx` clients keyed by `sni_hostname` (bounded by `_HTTP_POOL_MAX_HOSTS = 64`), preserving monkeypatch fallbacks in tests (`httpx.Client` / `httpx.AsyncClient` / `public_address`) and skipping `asyncio.to_thread` when the target URL uses a literal IP.
- `backend/app/core/net.py` validates literal IP hosts inline without invoking `socket.getaddrinfo`, preserving `blocked()` enforcement and error codes.
- `backend/app/main.py` configures the running event loop's default `ThreadPoolExecutor` to at least `config.thread_pool_size()` alongside AnyIO's thread limiter.
- `backend/app/services/run_bus.py` and `backend/app/services/run_execution.py` add `afinish(rid)` so `InMemoryRunBus` finishes inline without a threadpool hop while `RedisRunBus` retains shielded `write_in_thread` cleanup.
- Unit tests in `backend/tests/test_async_concurrency.py` cover SNI-isolated HTTP Tool pooling, literal-IP SSRF fast path, `afinish`, and asyncio executor sizing, alongside passing architecture/envelope/regression suites and improved local concurrency benchmarks.

## Validation Plan

- `backend/.venv/bin/pytest backend/tests/test_async_concurrency.py backend/tests/test_layers.py backend/tests/test_api_envelope.py backend/tests/test_review_hardening.py backend/tests/test_hardening.py backend/tests/test_agent_node.py backend/tests/test_live_run_history.py backend/tests/test_subgraphs_parallel.py backend/tests/test_browser_recipes.py backend/tests/test_packaging.py -q`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`
- Re-run local benchmark suite comparing `v0.17.0`, pre-optimization `develop` (`d0ebbe2b`), and `TASK-0411`.

## Related Artifacts

- `.factory-state/artifacts/REQ-0107-slim-packaging-async-concurrency.md`
- `.factory-state/tasks/done/TASK-0410-async-runtime-concurrency.md`
- `.factory-state/artifacts/REV-0400-http-pool-executor-tuning.md`
- `.factory-state/artifacts/QA-0400-http-pool-executor-tuning.md`

## Activity Log

- 2026-12-16: Created `TASK-0411` under `REQ-0107` after local benchmarking of `d0ebbe2b` exposed per-call HTTP Tool `AsyncClient`/`SSLContext` instantiation, literal-IP DNS thread hops, capped default asyncio executor (`min(32, cpu+4)`), and threadpool `InMemoryRunBus.finish` overhead.
- 2026-12-16: Implemented SNI-isolated HTTP Tool client pools with cached `SSLContext` (`nodes.py`), literal-IP SSRF fast path (`net.py`, `nodes.py`), `ThreadPoolExecutor` sizing in `main.py` lifespan, zero-hop `InMemoryRunBus.afinish` (`run_bus.py`, `run_execution.py`), unit tests (`test_async_concurrency.py`), and `CHANGELOG.md`; passed `124` backend checks (`124 passed, 5 skipped`), 3-way local benchmarks (`N=100` HTTP runs `2.404s -> 1.022s`, `14` threads, `150.1 MiB` RSS), `REV-0400`, and `QA-0400`; moved `TASK-0411` to `review`.
- 2026-12-16: Owner approved PR #478 merge after 24/24 CI checks passed; moved `TASK-0411` to `done` on PR #478.
