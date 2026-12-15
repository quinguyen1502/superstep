# Task

## Metadata

- Project: superstep
- Task ID: TASK-0406
- Title: Allow inline Dataset and Storage workflow grants in the Workflow Editor
- Status: todo
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Requirement IDs: REQ-0106
- Priority: P1
- Size: M

## Objective

Allow authorized users to grant or upgrade Dataset and Storage workflow permissions directly from the Workflow Editor inspector alerts without navigating away, while preserving non-downgrading cumulative permissions and keeping the secondary link to each resource's `Workflow access` tab.

## Acceptance Criteria

- `mergeDatasetGrant` in `frontend/src/lib/datasets.ts` and `mergeStoragePermission` in `frontend/src/lib/storage.ts` perform cumulative non-downgrading permission upgrades (`read` + `write` -> `read_write`, `allow_delete` preserved/enabled cleanly).
- `DatasetBindingNotice` (used in `DatasetNodeSettings` and `DatasetAgentSettings`) and `StorageGrantNotice` (used in `StorageFileSettings`, `StorageNodeSettings`, and `StorageAgentSettings`) expose an inline grant button when the workflow is saved and the user can manage the resource, refresh grant status immediately upon success, display inline API errors cleanly, and preserve the existing `Grant access` link.
- EN and VI locales define identical `datasetNode.grantNow` and `storage.grantNow` keys.
- Vitest unit tests, Playwright E2E tests (`inline-workflow-grants.spec.ts`, `storage-workflow.spec.ts`, `dataset-run-feedback.spec.ts`), `npm run build && npm run lint && npm test`, Factory hygiene, and CI pass cleanly.

## Validation Plan

- `npm run build && npm run lint && npm test`
- Playwright E2E: `frontend/e2e/inline-workflow-grants.spec.ts`, `frontend/e2e/storage-workflow.spec.ts`, `frontend/e2e/dataset-run-feedback.spec.ts`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/artifacts/REV-0395-inline-workflow-grants.md`
- `.factory-state/artifacts/QA-0395-inline-workflow-grants.md`

## Activity Log

- 2026-12-15: Created `TASK-0406` on branch `factory/task-0406-inline-workflow-grants`.
- 2026-12-15: Implemented cumulative `mergeDatasetGrant` / `mergeStoragePermission` helpers, inline grant buttons and status refresh across Dataset & Storage Workflow Editor inspectors, EN/VI locale keys, `workflow-grants.test.ts`, and `e2e/inline-workflow-grants.spec.ts`; verified `npm run build && npm run lint && npm test` and Playwright E2E (`4 passed`), and recorded `REV-0395` & `QA-0395`.
- 2026-12-15: Owner approved PR #472 merge after 24/24 CI checks passed; moved `TASK-0406` to `done`.
