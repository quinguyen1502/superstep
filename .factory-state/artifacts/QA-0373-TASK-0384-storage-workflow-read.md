# QA Report: Read Storage files in workflows

## Metadata

- Project: superstep
- QA ID: QA-0373
- Task ID: TASK-0384
- QA Owner: Antigravity
- Created: 2026-12-01
- Updated: 2026-12-01
- Outcome: pass

## Validation Scope

Verified backend storage workflow-grant persistence, runtime read authorization, LLM transient attachment execution, Studio Storage UI & File Preview, Editor workflow configuration, and Playwright end-to-end flows on branch `factory/task-0384-storage-workflow-read` using SQLite and filesystem storage.

## Acceptance Criteria Coverage

- Criterion: Two permitted workflows can read the same Storage file.
  - Result: Passed
  - Evidence: `backend/tests/test_storage_workflow_read.py` (deterministic LLM provider fixture verifies two distinct granted workflows receive the uploaded file content on run) and `frontend/e2e/storage-workflow.spec.ts`.
- Criterion: An authorized `file_id` reference via workflow input/state field works.
  - Result: Passed
  - Evidence: `backend/tests/test_storage_workflow_read.py` (`source="input"` dynamic `file_id` resolution) and `frontend/e2e/storage-workflow.spec.ts` (`doc_id` state field run trace asserting `Attachments: document quarterly-report.csv`).
- Criterion: Revoked, deleted, mismatched-scope, oversized, and unsupported files fail explicitly without leaking stale metadata or content.
  - Result: Passed
  - Evidence: `backend/tests/test_storage_workflow_read.py` (grant revocation, team member removal, deleted/pending files, personal/team scope mismatch, non-UTF-8 / unsupported extension, `STUDIO_STORAGE_READ_MAX_KB` limit, API hook/ad-hoc run denial, `RunWorker` queued re-check, `WorkflowService` export refusal `STORAGE_EXPORT_UNAVAILABLE`, and Alembic downgrade guard) and `frontend/e2e/storage-workflow.spec.ts` (revocation + deletion recovery UI showing the localized unavailable-file hint and grant warning).
- Criterion: Workflow state, checkpoints, and trace contain no file contents.
  - Result: Passed
  - Evidence: `backend/tests/test_storage_workflow_read.py` asserts persisted run state, trace events, and checkpoints exclude Storage file bytes and text.

## UX And Accessibility Coverage

- Criterion: Studio Storage layout, Upload Dialog, List/Grid extension icons, File Preview Dialog, Workflow access tab, and Editor LLM settings meet UI conventions across desktop/mobile and EN/VI light/dark modes.
  - Result: Passed
  - Evidence: `frontend/e2e/storage.spec.ts` and `frontend/e2e/storage-workflow.spec.ts` (4/4 Chromium scenarios passing, `scrollWidth === 390` on mobile `390x844` VI dark views, typed-name confirmation on file/collection deletion and grant revocation, keyboard file chooser + drag-and-drop recovery inside Upload Dialog, CSV Table/Raw preview toggle), visual inspection of 2x Retina screenshots, `npm run lint` (`ui-class check: no hits`), and `src/lib/__tests__/locales.test.ts`.

## Checks Performed

- `cd backend && .venv/bin/python -m pytest -q tests/test_storage_workflow_read.py tests/test_storage_library.py tests/test_layers.py tests/test_api_envelope.py tests/test_db_migrations.py tests/test_attachment_models.py` -> **29 passed, 14 skipped** (PostgreSQL/MinIO parametrized cases skipped without external DB/S3 env vars).
- `cd frontend && npm run lint && npm test && npm run build` -> **passed** (`oxlint` 0 errors, `check-ui-classes.mjs --strict`: `ui-class check: no hits`, Vitest **44 test files / 195 tests passed**, TypeScript and Vite production builds succeeded).
- `cd frontend && PW_CHROME=... npm run e2e -- e2e/storage.spec.ts e2e/storage-workflow.spec.ts` -> **4 passed** (Chromium headless against live FastAPI + Vite devServer).
- `grep` hard-coded color check on `frontend/src/pages/Storage.tsx` and `frontend/src/components/storage/` -> **no hits**.
- `git diff --check` -> **clean**; artifact-ID / `.factory-state` hygiene grep on product diff -> **no hits**.

## Defects

- None open.

## Gaps Or Untested Areas

- Parametrized PostgreSQL database tests and S3/MinIO object-store parity cases (`pytest` skipped in local SQLite/filesystem environment).

## Residual Risk

- PostgreSQL + S3/MinIO workflow-read parity and full operator backup/restore rehearsal remain gated on CI and [TASK-0385](../tasks/todo/TASK-0385-storage-mvp-acceptance.md).

## Assumptions

- Local SQLite + filesystem validation is representative of application logic; provider-specific persistence and S3 behavior is validated in CI and `TASK-0385`.

## Required Follow-Up

- Run full CI workflow and complete [TASK-0385](../tasks/todo/TASK-0385-storage-mvp-acceptance.md) before general enablement.

## QA Decision

conditionally passed with documented risk
