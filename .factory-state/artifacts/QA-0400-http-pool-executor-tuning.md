# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0400
- Task ID: TASK-0411
- QA Owner: AI Software Factory & Thái Quí Nguyễn (owner approved merge)
- Created: 2026-12-16
- Updated: 2026-12-16
- Outcome: pass

## Validation Scope

`TASK-0411` on `factory/task-0411-http-pool-executor-tuning` against `origin/develop` (`d0ebbe2b`): SNI-isolated HTTP Tool client pooling with cached `SSLContext`, literal-IP SSRF fast path in `net.public_address` / `nodes.ahttp_send`, `asyncio` default `ThreadPoolExecutor` sizing via `STUDIO_THREAD_POOL_SIZE`, and `RunBus.afinish`.

## Acceptance Criteria Coverage

- Criterion: SNI-isolated HTTP Tool pooling, cached `SSLContext`, literal-IP SSRF fast path, `asyncio` executor sizing, and `RunBus.afinish` work reliably and pass architecture/envelope/regression tests.
  - Result: pass
  - Evidence: `124 passed, 5 skipped` in `20.19s` across 10 backend pytest files (`test_async_concurrency.py`, `test_layers.py`, `test_api_envelope.py`, `test_review_hardening.py`, `test_hardening.py`, `test_agent_node.py`, `test_live_run_history.py`, `test_subgraphs_parallel.py`, `test_browser_recipes.py`, `test_packaging.py`) with `BypassSandbox: true` for loopback socket tests. New unit tests verified identical-loop client reuse + SNI isolation, `socket.getaddrinfo` bypass + `HTTP_TOOL_URL_BLOCKED` enforcement for literal IPs, `InMemoryRunBus`/`RedisRunBus` `afinish`, and `loop._default_executor._max_workers >= 72`.
- Criterion: Benchmark confirms measurable runtime/concurrency gains over `d0ebbe2b` and `v0.17.0`.
  - Result: pass
  - Evidence: In 3-way local benchmarking of concurrent 2-node HTTP workflows (`50 ms` server delay per node): `N=20` improved `0.589s -> 0.305s` (-48.2%, `8` peak threads vs `87` on `v0.17.0`), `N=50` improved `1.286s -> 0.611s` (-52.5%, `14` peak threads vs `206`), and `N=100` improved `2.404s -> 1.022s` (-57.5%, `97.88 runs/s`, beating both `d0ebbe2b` at `41.6 runs/s` and `v0.17.0` at `1.219s` / `82.06 runs/s` with `14` threads vs `414` and `150.1 MiB` RSS vs `234.7 MiB`). Live Uvicorn mixed load (`40` WS + `100` REST) passed 100% requests with `ws_p95=766.9 ms` (vs `850.6 ms` on `d0ebbe2b` and `833.9 ms` on `v0.17.0`) and `65` peak OS threads (vs `171` on `v0.17.0`).
- Criterion: Factory hygiene and unique artifact IDs pass.
  - Result: pass
  - Evidence: `factory validate --only hygiene` and `factory ids check --ref origin/develop` exited `0`.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| Targeted backend pytest suites (`10` files, loopback allowed) | Passed | `124 passed, 5 skipped` in `20.19s` |
| 3-way local HTTP workflow concurrency benchmark (`N=20/50/100`) | Passed | `N=100` wall `1.022s` (`2.35x` faster vs `d0ebbe2b`), `14` peak threads, `150.1 MiB` RSS |
| 3-way live Uvicorn mixed benchmark (`40` WS + `100` REST) | Passed | `40/40` WS + `100/100` REST OK, `ws_p95=766.9 ms`, `65` peak OS threads (`v0.17.0`: `171`) |
| `factory validate --only hygiene` & `factory ids check --ref origin/develop` | Passed | Exited `0` |

## Gaps And Residual Risk

- Full CI matrix (Postgres 17 + Redis 7, Python 3.12, frontend build, Playwright E2E) executes on GitHub Actions upon opening the PR.

## QA Decision

pass
