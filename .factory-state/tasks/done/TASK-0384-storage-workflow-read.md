# Read Storage files in workflows

## Metadata

- Project: superstep
- Task ID: TASK-0384
- Status: done
- Owner: project owner
- Requirement IDs: REQ-0105
- Design IDs: DES-0010
- Architecture IDs: ARCH-0006

## Objective

Deliver the upload-to-run loop with a reference held in workflow state.

## Scope

- In scope: Authorized file picker and input-field mapping, a bounded reader for the LLM node for UTF-8 text and CSV, collection read grants, and trusted runtime resolution.
- Out of scope: Workflow writes, sandbox filesystem access, public execution, and export bindings.

## Inputs And Related Artifacts

- [Requirement](../../artifacts/REQ-0105-storage-mvp.md)
- [Design](../../artifacts/DES-0010-storage-mvp.md)
- [Architecture](../../artifacts/ARCH-0006-storage-mvp.md)
- [Plan](../../artifacts/PLAN-0022-storage-mvp.md)
- [Attachment storage decision](../../decisions/DEC-0074-attachment-storage.md)

## Expected Outputs And Implementation Notes

Reuse the transient input pattern and authorize actor and workflow grant at read time. Preserve stable file IDs and explicit limits.

## Dependencies

- [TASK-0383](../done/TASK-0383-storage-studio.md)

## Acceptance Criteria

- Two permitted workflows can read the same file; an authorized input reference works. Revoked, deleted, mismatched-scope and unsupported files fail explicitly. State and trace contain no file content.

## Validation Plan

- Run workflow validation and worker tests. Use a deterministic model fixture to prove the intended file reached the consumer. Cover queue and revocation, trace redaction, and database parity.

## Implementation And Evidence

- Added `storage_workflow_grants` (`StorageWorkflowGrant` + additive migration `0078_storage_workflow_grants` with SQLite transaction-safe downgrade guard) and explicit cascade cleanup on workflow/collection deletion.
- Added `backend/app/engine/storage_files.py`, `Ports.storage_read`, static workflow validation (`STORAGE_FILE_CONFIG_INVALID`, `STORAGE_FILE_FIELD_UNKNOWN`, `STORAGE_FILE_FIELD_NOT_STRING`), subgraph `_storage_scope` propagation, and transient LLM attachment injection in `backend/app/engine/nodes.py` so file contents never enter state, checkpoints, or trace events.
- Added `StorageRuntimeService` (`backend/app/services/storage_runtime.py`) enforcing actor resource visibility, workflow run permission, personal/team collection scope, saved workflow read grants, interactive/test run sources (`ui`/`test`), UTF-8 `.txt`/`.csv` validation, and `STUDIO_STORAGE_READ_MAX_KB` (default 64 KiB) bounded reads; added collection access/grant routes and single-file metadata lookup in `backend/app/api/routes/storage_library.py`; added authoring validation and export refusal (`STORAGE_EXPORT_UNAVAILABLE`) in `WorkflowService`.
- Added the Studio `Workflow access` tab (`StorageAccessPanel`, constrained to `max-w-2xl`) with exact-name confirmation revocation, the Editor LLM `Read Storage file` configuration (`StorageFileSettings`) supporting collection/file search picking, `?tab=access&workflow=` grant shortcuts, string state-field `file_id` mapping, and recoverable unavailable states.
- Updated the Studio Storage experience (`Storage.tsx`, `StorageCollectionPanel`, `StorageUploadDialog`, `StorageFileIcon`, `StorageFilePreviewDialog`) with a collapsible collection sidebar, breadcrumb header with actions menu, full-width panel tabs, single-row search and List/Grid toggle with extension-based file icons, upload inside a dialog, and bounded in-browser file preview (CSV/TSV table/raw toggle, formatted JSON, plain escaped text/code, images, PDF, audio, video).
- Reviewed and QA'd in [REV-0373](../../artifacts/REV-0373-TASK-0384-storage-workflow-read.md) and [QA-0373](../../artifacts/QA-0373-TASK-0384-storage-workflow-read.md). Owner approved implementation and UI updates for PR #445 finalization.
- Verified with:
  - `cd backend && .venv/bin/python -m pytest -q tests/test_storage_workflow_read.py tests/test_storage_library.py tests/test_layers.py tests/test_api_envelope.py tests/test_db_migrations.py tests/test_attachment_models.py`: 29 passed, 14 skipped (PostgreSQL/MinIO parametrized cases require external DB/S3 test env vars).
  - `npm run lint && npm test && npm run build`: passed across frontend, `@superstep/react`, and `@superstep/sdk` (including locale, issue catalog, UI class checks, and 44 Vitest test files / 195 unit tests).
  - `cd frontend && PW_CHROME=... npm run e2e -- e2e/storage.spec.ts e2e/storage-workflow.spec.ts`: 4 passed on Chromium against SQLite + filesystem storage.
- Residual risk: PostgreSQL and S3/MinIO workflow-read parity and operator backup/restore rehearsal remain for CI and TASK-0385.
