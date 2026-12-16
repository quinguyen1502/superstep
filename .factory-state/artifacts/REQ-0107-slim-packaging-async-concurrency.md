# Slim Packaging and Async Runtime Concurrency

## Metadata

- Project: superstep
- Requirement ID: REQ-0107
- Status: Implemented
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-16
- Source: Owner approved implementing Roadmap 1 (slim packaging, lite container image, and async non-blocking run concurrency) before considering any future Rust migration.

## Objective

Reduce container footprint, idle memory usage, and production dependency bloat while unlocking high-concurrency non-blocking workflow execution on the existing FastAPI + LangGraph Python stack.

## Scope

1. **Phase 1 — Dependency Hygiene, Multi-Stage Dockerfiles & Lite Image (`TASK-0409`)**:
   - Move test-only packages (`pytest`, `pytest-cov`, `fakeredis`, `respx`, `aiosmtpd`) out of production base dependencies into optional `test` and `dev` extras in `backend/pyproject.toml`, keeping runtime libraries (`pyyaml`, `jsonschema`) in base dependencies.
   - Refactor root `Dockerfile` into multi-stage builds (`web`, `deno`, `py-builder`, `lite`, `full` default) so `lite` omits Deno and host Code node tooling (`STUDIO_ENABLE_CODE_NODES=0`) and neither `lite` nor `full` installs test dependencies or duplicate app copies.
   - Refactor `backend/Dockerfile` to use a multi-stage virtualenv builder so `curl` and build artifacts are excluded from the runtime stage.
   - Build, smoke-test, Trivy-scan, and publish the `-lite` container target in `.github/workflows/image.yml`, keep `attachment-s3` CI working with `[s3,test]`, verify packaging invariants via `test_packaging.py`, and document `superstep-lite` in EN/VI deploy docs and `CHANGELOG.md`.
2. **Phase 2 — Async Non-Blocking Run Engine, Job Queue & DB/Threadpool Tuning (`TASK-0410`)**:
   - Add async workflow execution (`arun_stream`, async LLM/HTTP/Decision/Agent nodes, pooled async `httpx` clients) so concurrent runs waiting on LLM/HTTP/MCP I/O do not pin OS threads.
   - Add non-blocking `JobQueue.adequeue` for `InMemoryJobQueue` and `RedisJobQueue`.
   - Expose configurable PostgreSQL pool sizing (`STUDIO_DB_POOL_*`) and SQLite WAL tuning, configurable AnyIO threadpool capacity (`STUDIO_THREAD_POOL_SIZE`), and non-blocking `ws_run` authentication/planning handshakes.

## Acceptance Criteria

- Production container images (`superstep`, `superstep-lite`, `superstep-api`) install zero test-only dependencies (`pytest`, `fakeredis`, `respx`, `aiosmtpd`) while preserving all runtime functionality and passing `factory deps apply --allow-network`.
- Root `Dockerfile` produces both the default `full` target (backward-compatible all-in-one image with Deno) and the `lite` target (`STUDIO_ENABLE_CODE_NODES=0`, no Deno binary/cache), verified in CI smoke tests and Trivy scans.
- Async workflow execution (`arun_stream`) and non-blocking `ws_run` / `RunWorker` pipelines run concurrent I/O-bound workflows without thread-per-run starvation and preserve full compatibility with existing sync/test callers and `tests/test_layers.py`.

## Related Artifacts

- `.factory-state/tasks/done/TASK-0409-slim-packaging-lite-image.md`
- `.factory-state/tasks/done/TASK-0410-async-runtime-concurrency.md`
- `.factory-state/tasks/done/TASK-0411-http-pool-executor-tuning.md`
