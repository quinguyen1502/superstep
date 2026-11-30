# Storage library in Studio

## Metadata

- Project: superstep
- Task ID: TASK-0383
- Status: done
- Owner: project owner
- Requirement IDs: REQ-0105
- Design IDs: DES-0010
- Architecture IDs: ARCH-0006

## Objective

Make authorized file collections and file operations available within Studio.

## Scope

- In scope: Top-level navigation, personal/team collections, file list, search, usage, drag-and-drop or file picker, progress, download, and shared ConfirmDeleteDialog.
- Out of scope: Provider configuration dialogs and workflow node settings.

## Inputs And Related Artifacts

- [Requirement](../../artifacts/REQ-0105-storage-mvp.md)
- [Design](../../artifacts/DES-0010-storage-mvp.md)
- [Architecture](../../artifacts/ARCH-0006-storage-mvp.md)
- [Plan](../../artifacts/PLAN-0022-storage-mvp.md)
- [Attachment storage decision](../../decisions/DEC-0074-attachment-storage.md)

## Expected Outputs And Implementation Notes

Reuse list, permission, alert, form and confirmation primitives. Make file operations and errors accessible and localized.

## Dependencies

- [TASK-0382](../done/TASK-0382-storage-foundation.md)

## Acceptance Criteria

- Upload progress, failed upload, empty collection, read-only view, download, and typed deletion work with mouse and keyboard. No stale metadata remains visible after a permission error.

## Validation Plan

- Run frontend lint, build, locale checks and Playwright. Capture EN/VI, light/dark, narrow and desktop states.

## Implementation and evidence

- Studio adds a feature-gated Storage destination with collections, usage, file search, single-file upload and retry, and authorized download and deletion.
- Access failures clear existing detail and file metadata and reload the catalog under the current permissions.
- [Review](../../artifacts/REV-0372-TASK-0383-storage-studio.md) and [QA](../../artifacts/QA-0372-TASK-0383-storage-studio.md) record the local checks and assumptions. The owner accepted the Studio implementation after the mobile spacing change and asked to continue.
