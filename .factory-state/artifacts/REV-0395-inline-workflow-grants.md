# Review

## Metadata

- Project: superstep
- Review ID: REV-0395
- Task ID: TASK-0406
- Reviewer: AI Software Factory & Thái Quí Nguyễn (owner approved merge)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: approved

## Review Scope

`factory/task-0406-inline-workflow-grants` against `origin/develop` (`874281f5`):
- Pure upgrade helpers: `frontend/src/lib/datasets.ts` (`mergeDatasetGrant`), `frontend/src/lib/storage.ts` (`mergeStoragePermission`), `frontend/src/lib/workflow-grants.test.ts`.
- Dataset inline grant UI: `frontend/src/components/datasets/use-dataset-node-binding.ts`, `frontend/src/components/datasets/dataset-picker.tsx`, `frontend/src/components/datasets/dataset-node-settings.tsx`, `frontend/src/components/datasets/dataset-agent-settings.tsx`.
- Storage inline grant UI: `frontend/src/components/storage/storage-picker.tsx`, `frontend/src/components/storage/storage-file-settings.tsx`, `frontend/src/components/storage/storage-node-settings.tsx`, `frontend/src/components/storage/storage-agent-settings.tsx`.
- Locales, E2E & Changelog: `frontend/src/locales/{en,vi}.json`, `frontend/e2e/inline-workflow-grants.spec.ts`, `CHANGELOG.md`.

## Reference Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/tasks/done/TASK-0406-inline-workflow-grants.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- None.

## Architecture, Security & UI Alignment

- **Authorization & Safety**: Inline grant actions invoke existing RBAC-enforced PUT grant endpoints and only render when the workflow is already saved, the user can manage the resource (`canManageDataset` / `status.in_scope && status.can_manage`), and the editor is not read-only (`disabled={disabled || granting}`). Permissions are upgraded cumulatively via pure helpers (`read` + `write` -> `read_write`, `allow_delete` preserved) so adding a write step never silently strips read access or vice versa.
- **UI & Locale Parity (`DEC-0008`)**: Uses standard shadcn `Button` and `Alert` components, clears transient API errors on selection changes, keeps the secondary `Grant access` shortcut link intact, passes `oxlint`, strict `check-ui-classes.mjs`, and `locales.test.ts`.
- **File Sizes**: All created/modified implementation and test files remain compact (`37` to `297` lines each, well under 600 lines).

## Review Decision

approved
