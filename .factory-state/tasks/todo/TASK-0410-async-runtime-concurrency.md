# Task

## Metadata

- Project: superstep
- Task ID: TASK-0410
- Title: Implement async workflow execution, pooled HTTP clients, non-blocking job queue, and DB/threadpool tuning
- Status: todo
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Requirement IDs: REQ-0107
- Depends On: TASK-0409
- Priority: P1
- Size: L

## Objective

Eliminate thread-per-run and thread-per-request blocking on workflow execution, LLM/HTTP/MCP calls, job queue dequeueing, WebSocket handshakes, and database connection pools so a single backend instance can serve high-concurrency I/O workloads efficiently.

## Acceptance Criteria

- `backend/app/engine/runtime.py`, `compiler.py`, `nodes.py`, `providers.py`, `llm.py`, `decisions.py`, and `agents.py` provide async execution (`arun_stream` using `app.astream(...)`) and pooled `httpx.AsyncClient` calls for OpenAI/Anthropic/Ollama/OpenAI-compatible/Decision/HTTP Tool nodes while preserving existing sync test helpers and mock parity.
- `run_execution.py` executes `arun_stream` directly on the event loop when available (with safe thread fallback for imported LangGraph repos or injected sync test stubs).
- `JobQueue` adds `adequeue` for `InMemoryJobQueue` and `RedisJobQueue` (`async_redis`), removing per-second threadpool blocking in `RunWorker.loop`.
- `Database` and `core/config.py` expose configurable PostgreSQL pool settings (`STUDIO_DB_POOL_SIZE`, `STUDIO_DB_MAX_OVERFLOW`, `STUDIO_DB_POOL_TIMEOUT`), SQLite WAL/synchronous tuning, and configurable AnyIO threadpool tokens (`STUDIO_THREAD_POOL_SIZE`).
- `ws_run` moves blocking authentication and run planning off the event loop before accepting/streaming.
- Concurrency and regression tests pass alongside `tests/test_layers.py` and `tests/test_api_envelope.py`.

## Validation Plan

- `cd backend && .venv/bin/python -m pytest -q`
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py -q`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate`

## Related Artifacts

- `.factory-state/artifacts/REQ-0107-slim-packaging-async-concurrency.md`
- `.factory-state/tasks/todo/TASK-0409-slim-packaging-lite-image.md`

## Activity Log

- 2026-12-15: Created `TASK-0410` under `REQ-0107` (depends on `TASK-0409`).
