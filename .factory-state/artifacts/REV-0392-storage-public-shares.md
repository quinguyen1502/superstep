# Review

## Metadata

- Project: superstep
- Review ID: REV-0392
- Task ID: TASK-0403
- Reviewer: AI Software Factory (advisory; awaiting owner merge review)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: approved

## Review Scope

`factory/task-0403-storage-public-shares` against `origin/develop` (`8b643a48`):
- Backend migration & models: `0081_storage_shares.py`, `models/storage_share.py`, `models/__init__.py`.
- Backend repositories, schemas, services & routes: `repositories/storage_shares.py`, `repositories/storage_library.py` (SQLite cascade cleanup with partial-downgrade `has_table` safety), `schemas/storage_shares.py`, `services/storage_shares.py`, `services/storage_library.py`, `core/config.py`, `core/errors.py`, `docs/api-errors.md`, `api/dataset_share_http.py`, `api/routes/storage_shares.py`, `api/deps.py`, `api/routes/__init__.py`.
- Frontend: `lib/storage-shares.ts`, `lib/storage.ts` (`saveBlobDownload`), `lib/api.ts`, `App.tsx`, `pages/PublicStorage.tsx`, `pages/Storage.tsx`, `components/storage/storage-file-preview-dialog.tsx` (`loadBlob` reuse), `storage-share-dialogs.tsx`, `storage-shares-panel.tsx`, `storage-collection-panel.tsx`, `locales/en.json`, `locales/vi.json`.
- Tests: `backend/tests/test_storage_shares.py`, `frontend/e2e/storage-shares.spec.ts`.

## Reference Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/artifacts/PLAN-0023-storage-phase-2.md`
- `.factory-state/tasks/done/TASK-0403-storage-public-shares.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- Anonymous downloads fetch Blobs via `X-Storage-Share` rather than opening a direct browser GET URL so the secret token stays exclusively in the `#<token>` URL fragment and request header, preventing token leakage to proxy logs, browser download history URLs, and `Referer` headers (consistent with `DatasetShare`).

## Architecture, Security & UI Alignment

- **Layering (`DEC-0009`)**: Verified via `tests/test_layers.py` — routers delegate cleanly to `StorageShareService` -> `StorageShareRepository` / `StorageService`, with no FastAPI imports in services and additive SQLite/PostgreSQL Alembic migration `0081` (including the SQLite transaction-anchor pattern before `DROP INDEX` / `DROP TABLE` on downgrade).
- **Security & Privacy**: Secret tokens (`stsh_` + 43 urlsafe chars) are hashed with SHA-256 (`pat_service.digest`) before persistence and returned once only on create and rotate; public routes enforce IP + link rate limits (`RATE_LIMITED` + `Retry-After`), return uniform 404 `STORAGE_SHARE_NOT_FOUND` across missing/malformed/revoked/expired/deleted-file tokens, strip `Cache-Control: no-store`, `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer`, and stream downloads through `file_download()` (`Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox`).
- **DRY & UI Conventions (`DEC-0008`, `DEC-0025`)**: Reused `StorageFilePreviewDialog` (`loadBlob`) and `saveBlobDownload` across authenticated Storage and `/storage-view`, kept `useConfirmDelete` requiring exact share name on revoke, avoided hard-coded palette classes, and maintained full EN/VI locale parity.
- **File Sizes**: All created and edited files remain under the 600-line ceiling (max 513 lines in `storage-collection-panel.tsx`).

## Review Decision

approved
