# Task

## Metadata

- Project: superstep
- Task ID: TASK-0403
- Title: Add public share links for Storage files and collections
- Status: todo
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Requirement IDs: REQ-0106
- Phase: Milestone 1B (PLAN-0023)
- Priority: P1
- Size: L

## Objective

Add token-based read-only public share links for single Storage files and entire collections following Superstep's fragment-and-header security model (`/storage-view#<token>` and `/api/public/v1/storage-view`), with hashed token storage, rotation/revocation, optional expiration, IP/link rate limits, XSS-safe download headers, and Studio share management UI.

## Acceptance Criteria

- Alembic migration `0081_storage_shares` creates `storage_shares` (`id`, `collection_id` CASCADE, nullable `file_id` CASCADE, `name`, unique `token_hash` String(64), nullable `expires_at`, `created`, `updated`, nullable `revoked`, and collection/file indexes) with symmetric SQLite/PostgreSQL upgrade/downgrade and explicit SQLite cascade cleanup in `StorageRepository`.
- `StorageShareService`, `StorageShareRepository`, schemas, error code `STORAGE_SHARE_NOT_FOUND` (catalog + `docs/api-errors.md` + EN/VI locales), and config rate limits (`public_storage_rate_ip`, `public_storage_rate_link`) implement authenticated management (`GET/POST`, rotate, revoke with `RESOURCES_MANAGE` + audit logging + demo write guard) and anonymous read-only public endpoints (`GET /api/public/v1/storage-view`, `/files`, `/download`, `/files/{file_id}/download` via `X-Storage-Share`).
- `DatasetShareHeaders` and `file_download` enforce `Cache-Control: no-store`, `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer`, `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, and `Content-Security-Policy: sandbox` on Storage share pages/APIs/downloads; all invalid, malformed, revoked, expired, or deleted-file tokens return uniform 404 `STORAGE_SHARE_NOT_FOUND`.
- Frontend adds `/storage-view` (`PublicStoragePage`) hidden from Studio chrome and `/login` redirect, `Share links` tab + quick file share action in `StorageCollectionPanel`, `StorageSharesPanel`, create/one-time-link dialogs, `useConfirmDelete` revoke flow (`DEC-0025`), and full EN/VI locale parity.
- Backend pytest (`test_storage_shares.py` + regression/layer/envelope suites), `npm run build && npm run lint && npm test`, Playwright E2E (`e2e/storage-shares.spec.ts` + `e2e/storage.spec.ts`), Factory hygiene, and CI pass cleanly.

## Validation Plan

- `backend/.venv/bin/pytest backend/tests/test_storage_shares.py backend/tests/test_storage_library.py backend/tests/test_storage_workflow.py backend/tests/test_storage_workflow_write.py backend/tests/test_dataset_shares.py backend/tests/test_layers.py backend/tests/test_api_envelope.py`
- `npm run build && npm run lint && npm test`
- Playwright E2E: `frontend/e2e/storage-shares.spec.ts` and `frontend/e2e/storage.spec.ts`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/artifacts/PLAN-0023-storage-phase-2.md`
- `.factory-state/artifacts/REV-0392-storage-public-shares.md`
- `.factory-state/artifacts/QA-0392-storage-public-shares.md`

## Activity Log

- 2026-12-15: Created `TASK-0403` for Storage Phase 2 Milestone 1B (`StorageShare` — Public Share Links) on branch `factory/task-0403-storage-public-shares`.
- 2026-12-15: Implemented migration `0081_storage_shares`, `StorageShare` model, repository/service/schemas/routes, `DatasetShareHeaders` extension, `STORAGE_SHARE_NOT_FOUND` catalog + EN/VI locales, Studio `Share links` tab/quick share UI, and `/storage-view` public viewer. Passed backend pytest (`38 passed, 34 skipped`), `npm run build && npm run lint && npm test`, and Playwright E2E (`4/4 passed`). Recorded `REV-0392` and `QA-0392` and moved `TASK-0403` to `qa`.
- 2026-12-15: Owner approved PR #469 (`25/25` CI checks passed). Moved `TASK-0403` to `done` on the same PR for squash-merge into `develop`.
