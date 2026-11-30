# Review the Storage library in Studio

## Metadata

- Project: superstep
- Review ID: REV-0372
- Task ID: TASK-0383
- Reviewer: Codex
- Created: 2026-11-30
- Updated: 2026-11-30
- Outcome: Studio implementation accepted by the owner after mobile spacing QA

## Scope and findings

- Reviewed the feature-gated route, collection and file views, team scope picker, upload and retry, download and typed deletion against the Storage API and UI conventions.
- Reads and writes use the shared API client. The upload progress transport preserves the session cookie, CSRF header and envelope handling. A retry keeps the same upload key and payload.
- Collection metadata, file results and open confirmations are cleared on access loss. Outstanding reads and downloads are aborted. The catalog is fetched again under the current permissions.
- Write controls use permissions returned by the server. Collection creation offers personal ownership and teams the user belongs to. The shared exact-name dialog precedes both delete operations.
- The UI review found the native file control showing through its disabled drop area. The final diff keeps it transparent while retaining keyboard access, and Playwright checks this state.
- Reviewed shadcn controls, theme tokens, EN/VI strings, alert severity, sizing and screenshots. No open blocking findings.

## Assumptions

- Studio transfers one file per upload. The private API and application proxy stream the transfer under the configured limits.
- The feature stays behind the existing Storage flag and the API remains the source of access decisions. Open views learn about revocation on the next request.

## Related evidence

- [Storage design](DES-0010-storage-mvp.md)
- [Storage plan](PLAN-0022-storage-mvp.md)
- [Storage Studio QA](QA-0372-TASK-0383-storage-studio.md)
