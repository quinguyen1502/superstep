# Task

## Metadata

- Project: superstep
- Task ID: TASK-0402
- Title: Add Storage workflow read/write node, Agent tools, and grant permissions
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Requirement IDs: REQ-0106
- Phase: Milestone 1A (PLAN-0023)
- Priority: P1
- Size: L

## Objective

Add workflow grant permissions (`read`, `write`, `read_write`), a dedicated `storage` canvas node (`read_file`, `write_file`, `list_files`), and `storage` Agent tools (`list_files`, `read_file`, `write_file`) supporting UTF-8 `.txt`, `.csv`, `.md`, and `.json` files.

## Acceptance Criteria

- Alembic migration `0080_storage_grant_permissions` adds `permission` (`read` | `write` | `read_write`, server default `read`, check constraint `ck_storage_grants_permission`) on `storage_workflow_grants` with symmetric SQLite/PostgreSQL upgrade and downgrade.
- Storage grant routes and `StorageRuntimeService` persist and enforce `read`, `write`, and `read_write` permissions, requiring `RESOURCES_MANAGE` + `write`/`read_write` grant on write paths and keeping demo/public triggers blocked (`STORAGE_TRIGGER_UNAVAILABLE`).
- `write_file` validates `.txt`/`.csv`/`.md`/`.json` UTF-8 content, enforces bounded size limits, writes nothing on `dry_run`, and uses deterministic idempotency keys (`wf_<sha256>`) on live runs so retries never duplicate files.
- `storage` canvas node (`nodes.py`, `validator.py`, `subgraphs.py`, `templates.py`, `workflow_service.py`) and `storage` Agent tool (`agent_graph.py`, `agents.py`) execute end-to-end, redact raw `content` from Agent tool traces, and raise `STORAGE_EXPORT_UNAVAILABLE` on code export.
- Frontend adds `storage` node icon (`NODE_ICONS`), `Storage` node config panel, `storage` Agent tool settings, `StorageAccessPanel` permission selector/labels, matching EN/VI locale keys (`validation.STORAGE_NODE_CONFIG_INVALID`, updated error catalog strings), and strict UI lint compliance.
- Backend pytest, layer/envelope checks, frontend build/lint/vitest, Playwright `storage-workflow` & `storage` E2E specs, Factory hygiene, and CI pass cleanly.

## Validation Plan

- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py tests/test_storage_library.py tests/test_storage_workflow_read.py tests/test_storage_workflow_write.py tests/test_storage_acceptance.py -q`
- `npm run build && npm run lint && npm test`
- Playwright E2E: `frontend/e2e/storage-workflow.spec.ts` and `frontend/e2e/storage.spec.ts`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/artifacts/PLAN-0023-storage-phase-2.md`
- `.factory-state/artifacts/REQ-0105-storage-mvp.md`
- `.factory-state/artifacts/ARCH-0006-storage-mvp.md`
- `.factory-state/artifacts/REV-0391-TASK-0402-storage-workflow-read-write.md`
- `.factory-state/artifacts/QA-0391-TASK-0402-storage-workflow-read-write.md`

## Activity Log

- 2026-12-15: Created `REQ-0106`, `PLAN-0023`, and `TASK-0402` on `factory/task-0402-storage-workflow-read-write` from `origin/develop` (`1f1dafaf`).
- 2026-12-15: Implemented migration `0080_storage_grant_permissions`, grant permission routes/runtime, `storage` node + `storage` Agent tools (`.txt`/`.csv`/`.md`/`.json`), trace privacy updates (`runtime.py`, `agents.py`), frontend `StorageNodeSettings`/`StorageAgentSettings`/`StorageAccessPanel` + DRY `storage-picker.tsx`, and EN/VI locale parity. Passed backend (`24 passed, 20 skipped` Storage/layers/envelope; `21 passed` Agent), frontend build/lint/tests (`45/201`, `3/22`, `9/118`), and Playwright E2E (`5/5`). Recorded `REV-0391` and `QA-0391` and moved `TASK-0402` to `qa`.
- 2026-12-15: Owner approved PR #468 (`25/25` CI checks passed). Moved `TASK-0402` to `done` on the same PR for squash-merge into `develop`.
