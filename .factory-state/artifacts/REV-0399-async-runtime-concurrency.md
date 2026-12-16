# Review

## Metadata

- Project: superstep
- Review ID: REV-0399
- Task ID: TASK-0410
- Reviewer: AI Software Factory & Thái Quí Nguyễn (owner approved merge)
- Created: 2026-12-16
- Updated: 2026-12-16
- Outcome: approved

## Review Scope

`factory/task-0410-async-runtime-concurrency` against `origin/develop` (`d733b809`):
- Config, DB & ASGI runtime: `backend/app/core/config.py`, `backend/app/models/database.py`, `backend/app/main.py`, `backend/app/api/routes/runs_ws.py`.
- Queue, RunBus & Run execution: `backend/app/services/redis_async.py`, `backend/app/services/job_queue.py`, `backend/app/services/run_worker.py`, `backend/app/services/run_bus.py`, `backend/app/services/run_plan.py`, `backend/app/services/run_execution.py`.
- Engine async execution & pooled providers: `backend/app/engine/providers.py`, `backend/app/engine/providers_async.py`, `backend/app/engine/llm.py`, `backend/app/engine/model_policy.py`, `backend/app/engine/decisions.py`, `backend/app/engine/node_policy.py`, `backend/app/engine/effects.py`, `backend/app/engine/nodes.py`, `backend/app/engine/agents.py`, `backend/app/engine/agent_async.py`, `backend/app/engine/compiler.py`, `backend/app/engine/runtime.py`.
- Tests & Docs: `backend/tests/test_async_concurrency.py`, `.env.example`, `docs/deploy/env-vars.md`, `docs/deploy/env-vars.vi.md`, `handbook/docs/en/operate/deploy.md`, `handbook/docs/vi/operate/deploy.md`, `CHANGELOG.md`.

## Reference Artifacts

- `.factory-state/artifacts/REQ-0107-slim-packaging-async-concurrency.md`
- `.factory-state/tasks/doing/TASK-0410-async-runtime-concurrency.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- None.

## Architecture, Concurrency & Hygiene Alignment

- **Non-Blocking End-to-End Streaming**: Non-imported workflows run through `arun_stream` (`compile_workflow(..., async_nodes=True)` + `app.astream`) directly inside `run_execution.py`'s event-loop pump without spawning a thread per run, while preserving clean fallback to threaded execution for imported LangGraph repos or overridden `plan.events`. API cancel polling (`bus.ais_cancelled`) cancels slow in-flight LLM/HTTP tasks cleanly within 0.25s.
- **DRY Shared Logic & Monkeypatch Parity**: `runtime._StreamRunner` shares event normalization and error/Interrupt formatting identically across `run_stream` and `arun_stream`; `providers.py` factors request/parse helpers shared with `providers_async.py`; monkeypatched `providers.http_client`, `providers.*.invoke`/`invoke_tools`/`decide`, `nodes.call_llm`, and `agents.call_agent` are detected and honored cleanly.
- **Layer Boundaries & Line Ceilings (`DEC-0009`)**: `tests/test_layers.py` passes with zero cross-layer violations; every modified and created file remains strictly under 600 lines (max 505 lines in `providers.py`, 491 in `run_execution.py`, 455 in `agents.py`), with zero Factory IDs in product code, docs, or `.env.example`.

## Review Decision

approved
