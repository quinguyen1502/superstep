# Storage MVP design

## Metadata

- Project: superstep
- Design ID: DES-0010
- Status: Proposed
- Owner: project owner
- Related Requirements: REQ-0105
- Related Architecture: ARCH-0006

## User Flows

- Storage is in the main navigation. Show collections the signed-in user can access, with personal or team ownership. Creating a collection requires permission. Selecting one displays the files, a search field, file count and total size, and actions permitted for that collection.
- Upload is available from a button and a drop area. Show progress, failed items, limits and retry. A file enters the list and picker after it is ready. Download and delete appear where allowed. Use the shared typed confirmation for deletion.
- In a supported workflow node's Settings, an editor can pick a permitted collection and file, or map an input field carrying a file ID. The picker shows file name, type and size. A saved reference that becomes unavailable has clear guidance for replacing it and does not display metadata the editor may no longer see.
- Keep the list usable in a narrow layout. Preserve keyboard access to upload, search, row actions and the picker. Use localized errors, thematic status variants, and accessible live feedback for upload and failure.

## UX Acceptance Criteria

- Verify loading, empty, read-only, unavailable, progress and retry states in EN/VI, light/dark and desktop/mobile.
- An authorized editor uploads, selects, saves and runs without uploading the same file twice. A second authorized workflow can select the same file.
- Unauthorized collections and files do not appear in pickers or search results. Revocation or deletion produces a recoverable unavailable state.

## Assumptions

- Start with a collection and file list. Add deeper organization only when use cases require it.
- The current scope does not include use of Storage from public chat or public links.

## Related Artifacts

- [Requirement](REQ-0105-storage-mvp.md)
- [Architecture](ARCH-0006-storage-mvp.md)
- [Plan](PLAN-0022-storage-mvp.md)
