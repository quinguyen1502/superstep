# QA for the Storage library in Studio

## Metadata

- Project: superstep
- QA ID: QA-0372
- Task ID: TASK-0383
- QA Owner: Codex
- Created: 2026-11-30
- Updated: 2026-11-30
- Outcome: pass for Studio review

## Acceptance coverage

- Created personal and team collections against a temporary SQLite database with a filesystem byte store. Verified the empty collection, ownership badge, usage and file listing.
- Used the keyboard to open the native file chooser. Held the first upload to verify progress and then returned a recoverable storage error. The retry sent the original key, published one file and updated usage. Drag and drop published a separate team file.
- Checked case-insensitive accented search, the no-match state, exact downloaded bytes and filename, and the exact-name delete dialogs. Confirmed both file and empty-collection deletion.
- Signed in as a team viewer at 390 px. Verified read-only metadata and download access without write controls. Revoked membership through the real team API, triggered a search and verified that the collection and filename disappeared.
- Verified the disabled-feature navigation and an existing deep link in the disabled state.

## Validation and screenshots

- Passed root lint and production build, 331 workspace tests including the five locale checks, and 11 Chromium scenarios covering Storage and alignment.
- Passed 15 targeted backend tests. Nine provider or database cases were skipped because local QA used SQLite and a filesystem.
- Inspected the English desktop upload view in light mode and the Vietnamese mobile reader view in dark mode. Playwright captures `storage-upload-en-light-desktop.png` and `storage-reader-vi-dark-mobile.png`.
- Checked shadcn controls, token usage, input and action alignment, exact-name confirmation, focus and narrow-screen width.
- After owner feedback, verified mobile header spacing at 390 px. Playwright measures at least 8 px above the brand and below navigation. Lint, build and all 11 Chromium scenarios passed again.
- Passed Factory hygiene and the diff whitespace check.

## Residual risk and next scope

- Browser QA ran on Chromium. The upload error and feature-disabled responses were controlled in Playwright. Normal upload, read, deletion and team revocation used the real backend.
- The workflow reader and the cross-provider acceptance exercise are tracked separately in [the Storage plan](PLAN-0022-storage-mvp.md).

## QA decision

- Local acceptance passed and the owner accepted the mobile spacing update. Integration CI gates the final PR commit.
