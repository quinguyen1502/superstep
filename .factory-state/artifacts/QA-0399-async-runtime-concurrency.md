# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0399
- Task ID: TASK-0410
- QA Owner: AI Software Factory & Thái Quí Nguyễn (owner approved merge)
- Created: 2026-12-16
- Updated: 2026-12-16
- Outcome: pass

## Validation Scope

`TASK-0410` on `factory/task-0410-async-runtime-concurrency` against `origin/develop` (`d733b809`): non-blocking async workflow runtime (`arun_stream`, async LLM/Decision/HTTP/Agent nodes, pooled HTTP clients), non-blocking `JobQueue.adequeue`, configurable DB/AnyIO pools, SQLite WAL/NORMAL tuning, and `/ws/run` handshake offload.

## Acceptance Criteria Coverage

- Criterion: Concurrent I/O-bound workflows execute asynchronously without thread-per-run blocking, respect API cancellation/timeouts, and preserve sync test/monkeypatch compatibility.
  - Result: pass
  - Evidence: `backend/tests/test_async_concurrency.py` verified 16 concurrent 0.25s async runs completed concurrently under `1.5s` with 0 `run_execution` worker threads, prompt API cancel abort (`< 1.5s`), async `node_policy.alimit` `NodeTimeoutError`, pooled HTTP reuse, `nodes.call_llm` monkeypatch preservation, and `/ws/run` execution.
- Criterion: `JobQueue.adequeue`, `RunBus.ais_cancelled`, SQLite WAL/NORMAL pragmas, PostgreSQL pool config, AnyIO thread limiter, and architecture layers work without regressions.
  - Result: pass
  - Evidence: Combined local runs across `22` backend test files (`163 passed, 5 skipped` in `34.91s` + `83 passed, 1 skipped` in `25.11s`, `0` failed; skips are absent Postgres/Redis server tests run in CI), including `test_layers.py`, `test_api_envelope.py`, `test_agent_node.py`, `test_providers_streaming_embeddings.py`, `test_decisions.py`, `test_run_bus.py`, `test_run_one_step.py`, `test_run_plan.py`, `test_run_usage.py`, `test_live_run_history.py`, `test_chat_trigger_runs.py`, `test_public_chat_runs.py`, and `test_workflow_tool_runs.py`.
- Criterion: Deploy docs, handbook EN/VI builds, and Factory hygiene pass cleanly.
  - Result: pass
  - Evidence: Zensical EN (`2.24s`) and VI (`2.35s`) builds reported `No issues found`, `check_images.py site` reported `all images found`, and `factory validate --only hygiene` + `factory ids check --ref origin/develop` exited `0`.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| Backend providers, nodes, agent, fallback, layers & envelope pytest (`13` files, unsandboxed for local HTTP socket) | Passed | `163 passed, 5 skipped` in `34.91s` |
| Backend async concurrency, queue, bus, & run lifecycle pytest (`9` files) | Passed | `83 passed, 1 skipped` in `25.11s` |
| Handbook Zensical EN & VI builds + `check_images.py site` | Passed | EN `2.24s`, VI `2.35s` (`No issues found`), `all images found` |
| `factory validate --only hygiene` & `factory ids check --ref origin/develop` | Passed | Exited `0` |

## Gaps And Residual Risk

- Full PostgreSQL 17 + Redis 7 pytest matrix (`CI/Backend (pytest on Postgres 17 + Redis 7)`), `Backend (pytest, Python 3.12)`, and Playwright E2E shards run on GitHub Actions on the open PR (`postgresql` pool and real Redis `BLMOVE` integration are mocked locally).

## QA Decision

pass
