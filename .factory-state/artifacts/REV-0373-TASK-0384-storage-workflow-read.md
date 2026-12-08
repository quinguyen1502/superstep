# Review: Read Storage files in workflows

## Metadata

- Project: superstep
- Review ID: REV-0373
- Task ID: TASK-0384
- Reviewer: Antigravity
- Created: 2026-12-01
- Updated: 2026-12-01
- Outcome: approved for QA

## Review Scope

Reviewed the branch `factory/task-0384-storage-workflow-read` against `origin/develop` (`6732f88d`), covering:
- Backend persistence, migration, engine, runtime authorization, API routes, docs, and tests (`backend/app/models/storage_library.py`, `backend/app/migrations/versions/0078_storage_workflow_grants.py`, `backend/app/repositories/storage_library.py`, `backend/app/repositories/workflows.py`, `backend/app/engine/storage_files.py`, `backend/app/engine/ports.py`, `backend/app/engine/validator.py`, `backend/app/engine/subgraphs.py`, `backend/app/engine/nodes.py`, `backend/app/engine/issues.py`, `backend/app/services/storage_runtime.py`, `backend/app/services/storage_library.py`, `backend/app/services/run_service.py`, `backend/app/services/workflow_service.py`, `backend/app/api/routes/storage_library.py`, `backend/app/api/deps.py`, `backend/app/core/config.py`, `backend/app/core/errors.py`, `docs/api-errors.md`, `docs/deploy/env-vars.md`, `docs/storage-library.md`, `.env.example`, and `backend/tests/test_storage_workflow_read.py`).
- Frontend Editor/Workflow access UI, Studio Storage layout redesign, bounded File Preview Dialog, locales, unit tests, and E2E specs (`frontend/src/lib/storage.ts`, `frontend/src/pages/Storage.tsx`, `frontend/src/components/storage/*`, `frontend/src/components/editor/editor-config.tsx`, `frontend/src/components/studio-resource-nav.tsx`, `frontend/src/locales/en.json`, `frontend/src/locales/vi.json`, `frontend/src/components/storage/__tests__/storage-file-preview.test.ts`, `frontend/e2e/storage.spec.ts`, `frontend/e2e/storage-workflow.spec.ts`).

## Reference Artifacts

- [Requirement](REQ-0105-storage-mvp.md)
- [Design](DES-0010-storage-mvp.md)
- [Architecture](ARCH-0006-storage-mvp.md)
- [Plan](PLAN-0022-storage-mvp.md)
- [Task](../tasks/done/TASK-0384-storage-workflow-read.md)
- [Attachment storage decision](../decisions/DEC-0074-attachment-storage.md)
- [Storage QA](QA-0373-TASK-0384-storage-workflow-read.md)

## Findings

### Blocking

- No blocking findings.

### Non-Blocking

- Running `oxlint` reports pre-existing/non-blocking `react(only-export-components)` and `react(set-state-in-effect)` warnings on helper exports and effect hooks across Storage components (`0` errors, `ui-class check: no hits`).
- PostgreSQL and S3/MinIO workflow-read parity cases in the backend suite were skipped in local SQLite/filesystem validation and remain covered by CI and [TASK-0385](../tasks/todo/TASK-0385-storage-mvp-acceptance.md).

## Standards And Architecture Alignment

- Layer boundaries enforced (`tests/test_layers.py`): routes delegate to `StorageRuntimeService` / `StorageLibraryService`, engine accesses storage only through `Ports.storage_read`, and no FastAPI types or raw SQL appear outside approved layers.
- API envelope, error codes, and issue keys remain synchronized across `backend/app/core/errors.py`, `backend/app/engine/issues.py`, `docs/api-errors.md`, `frontend/src/locales/en.json`, and `frontend/src/locales/vi.json` (`tests/test_api_envelope.py` and `locales.test.ts`).
- Migration `0078_storage_workflow_grants` is additive and includes the SQLite pre-DDL statement guard for clean Alembic rollback (`tests/test_db_migrations.py`).
- Transient LLM attachment injection ensures file contents do not enter workflow state, checkpoints, or trace events; queued `RunWorker` and subgraph `_storage_scope` preserve actor, scope, and grant checks at read time.
- Exported workflows carrying Storage read bindings fail explicitly with `STORAGE_EXPORT_UNAVAILABLE` rather than leaking private file bindings or exporting broken references.
- Zero artifact IDs or `.factory-state/` references appear in product source, tests, or documentation diff.

## Design Alignment

- Matches [DES-0010](DES-0010-storage-mvp.md) and `docs/ui-conventions.md`: shadcn/ui primitives and theme tokens only, zero hard-coded colors, EN/VI glossary compliance, and exact-name typed confirmation (`ConfirmDeleteDialog`) for file deletion, collection deletion, and workflow grant revocation.
- Incorporates owner-approved Studio Storage UI updates aligned with `Datasets`: collapsible sidebar (`13rem` / `3.25rem`), breadcrumb header with actions dropdown, full-width panel tabs, single-row search + List/Grid toggle, extension-based file icons (`StorageFileIcon`), upload dialog (`StorageUploadDialog`), `max-w-2xl` workflow access panel, and bounded in-browser file preview (`StorageFilePreviewDialog` with CSV/TSV table/raw toggle, formatted JSON, plain escaped text/code, media object URLs, and download fallback).

## Validation Review

- Backend targeted suite (`tests/test_storage_workflow_read.py`, `tests/test_storage_library.py`, `tests/test_layers.py`, `tests/test_api_envelope.py`, `tests/test_db_migrations.py`, `tests/test_attachment_models.py`) passed: 29 passed, 14 skipped.
- Frontend checks (`npm run lint`, `npm test`, `npm run build`) passed: 0 lint errors, `ui-class check: no hits`, 44 test files / 195 tests passed, TypeScript and Vite production builds clean.
- Playwright E2E (`e2e/storage.spec.ts`, `e2e/storage-workflow.spec.ts`) passed: 4 passed across desktop (`1440x900`) and mobile (`390x844`) viewports in EN/light and VI/dark.

## Assumptions

- Read bindings support interactive/test run sources (`ui`/`test`) only; API hook, webhook, ad-hoc trigger, and exported standalone project execution remain out of scope for MVP.
- Browser file preview fetches via the existing authenticated file download endpoint and caps inline text decoding at 256 KiB (200 rows for delimited tables) with download fallback for larger or unsupported binaries.

## Required Follow-Up

- CI and [TASK-0385](../tasks/todo/TASK-0385-storage-mvp-acceptance.md) execute PostgreSQL + S3/MinIO parity and backup/restore rehearsal.

## Review Decision

approved for QA
