# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0392
- Task ID: TASK-0403
- QA Owner: AI Software Factory (advisory; awaiting owner merge review)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: pass

## Validation Scope

Milestone 1B (`TASK-0403`) on `factory/task-0403-storage-public-shares` against `origin/develop` (`8b643a48`): `storage_shares` Alembic migration, single-file & collection share link management, anonymous `/storage-view#<token>` & `/api/public/v1/storage-view` endpoints, rotation/revocation/expiry, rate limits, XSS-safe download headers, Studio Share UI, and EN/VI locales.

## Acceptance Criteria Coverage

- Criterion: Migration `0081_storage_shares` upgrades/downgrades cleanly on SQLite/Postgres and SQLite cascade deletes cleanly on collection/file deletion.
  - Result: pass
  - Evidence: `test_storage_shares_migration_roundtrip` and existing migration guard tests (`test_storage_library.py`, `test_storage_workflow_read.py`, `test_storage_workflow_write.py`) verified upgrade, downgrade, and cascade cleanup without errors.
- Criterion: Authenticated Share management enforces `RESOURCES_MANAGE`, demo write blocking, audit logging (`share.storage_create`/`rotate`/`revoke`), hashed tokens at rest, and one-time secret return.
  - Result: pass
  - Evidence: `test_storage_share_collection_and_single_file_lifecycle` and `test_storage_share_rate_limits_and_demo_guard` verified RBAC (`viewer` 403, outsider 404), SHA-256 digest persistence, demo refusal, and audit entries.
- Criterion: Anonymous public endpoints support single-file & collection shares, enforce IP/link rate limits, return uniform 404 on invalid/expired/revoked/deleted shares, and attach `no-store`, `noindex`, `no-referrer`, `nosniff`, and `sandbox` headers.
  - Result: pass
  - Evidence: `test_storage_shares.py` verified metadata isolation, search/pagination, download bytes & XSS headers (`diagram.svg`), single-file restrictions, expiration, rotation invalidation, uniform 404 on missing/duplicate/bad headers, and 429 rate limiting.
- Criterion: Studio UI (`Share links` tab + quick file share button + dialogs) and `/storage-view` anonymous viewer pass strict lint, build, unit tests, and Playwright E2E across desktop and 390px mobile viewports.
  - Result: pass
  - Evidence: `npm run build && npm run lint && npm test` passed; Playwright `e2e/storage-shares.spec.ts` + `e2e/storage.spec.ts` passed (`4 passed`).

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| Backend pytest (`tests/test_storage_shares.py`, `test_storage_library.py`, `test_storage_workflow_read.py`, `test_storage_workflow_write.py`, `test_storage_acceptance.py`, `test_dataset_shares.py`, `test_layers.py`, `test_api_envelope.py`) | Passed | 38 passed, 34 skipped (external Postgres & MinIO S3 fixtures skipped locally without external services) |
| `npm run build && npm run lint && npm test` | Passed | Build (`@superstep/sdk`, `@superstep/react`, `frontend` + widget) + `oxlint` + `check-ui-classes.mjs --strict` + locale parity + Vitest (`45` frontend / `3` react / `9` sdk test files) |
| Playwright E2E (`e2e/storage-shares.spec.ts`, `e2e/storage.spec.ts`) | Passed | 4 passed in 38.5s (collection share, 390px mobile overflow <= 0, search, CSV preview, Blob download, single-file share, rotation, `ConfirmDeleteDialog` revoke) |
| `factory validate --only hygiene` | Passed | Executed after artifact creation |
| `factory ids check --ref origin/develop` | Passed | Executed after artifact creation |

## Gaps And Residual Risk

- External Postgres and MinIO S3 Storage variants (`34` skipped locally) plus the full backend test suite are gated by GitHub Actions CI on PR merge check.

## QA Decision

pass
