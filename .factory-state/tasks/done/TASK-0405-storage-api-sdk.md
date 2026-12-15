# Task

## Metadata

- Project: superstep
- Task ID: TASK-0405
- Title: Add scoped Storage API tokens, public v1 Storage API, SDK clients, and Handbook updates
- Status: todo
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Requirement IDs: REQ-0106
- Phase: Milestone 1D (PLAN-0023)
- Priority: P1
- Size: L

## Objective

Add scoped `storage_api_tokens` (`sttok_`), the public OpenAPI-typed `/api/v1/storage/collections/{collection_id}/files` API, Python (`StorageClient` / `AsyncStorageClient`) and TypeScript (`StorageClient`) SDK clients, Studio Storage API token management UI, and updated EN/VI Handbook guides & reference configuration.

## Acceptance Criteria

- Alembic migration `0082_storage_api_tokens` creates `storage_api_tokens` (`id`, `collection_id` CASCADE, `issuer_id` CASCADE, `name`, `permission` IN `('read', 'write', 'read_write')`, `allow_delete`, unique `token_hash` String(64), `prefix`, `created`, `revoked`, and collection index) with symmetric SQLite/PostgreSQL upgrade/downgrade and explicit SQLite cascade cleanup.
- `StorageTokenService`, `StorageTokenRepository`, schemas, error codes (`STORAGE_TOKEN_NOT_FOUND`, `STORAGE_TOKEN_SCOPE` in catalog, `docs/api-errors.md`, EN/VI locales), and `DatasetShareHeaders` (`no-store` on `/tokens*`) implement collection token CRUD/rotate/revoke and Bearer `sttok_` v1 API endpoints (`listStorageFiles`, `uploadStorageFile`, `getStorageFile`, `downloadStorageFile`, `deleteStorageFile`).
- `openapi_public.py` + `scripts/gen_public_openapi.py` + `@superstep/sdk` schema generation expose the Storage v1 OpenAPI contract, and Python (`StorageClient`/`AsyncStorageClient`) + TypeScript (`StorageClient`) SDKs pass unit tests and `gen:check`.
- Studio adds `StorageTokensPanel` inside `StorageAccessPanel` (list, create, copy once, rotate, `useConfirmDelete` revoke requiring exact token name) with strict UI class lint and EN/VI locale parity.
- EN/VI Handbook (`guide/storage.md` and `reference/configuration.md`) cover Storage Phase 2 (workflow read/write, public share links, Studio MCP Storage tools, Storage API v1/tokens & SDKs, and rate limit env vars).
- Backend pytest, Python SDK pytest, TypeScript build/lint/test, Playwright E2E, Factory hygiene, and CI pass cleanly.

## Validation Plan

- `cd backend && .venv/bin/python -m pytest tests/test_storage_tokens.py tests/test_public_openapi.py tests/test_storage_shares.py tests/test_storage_library.py tests/test_storage_workflow_read.py tests/test_storage_workflow_write.py tests/test_studio_mcp.py tests/test_layers.py tests/test_api_envelope.py -q`
- `cd sdk/python && ../../backend/.venv/bin/python -m pytest tests/test_storage.py tests/test_dataset.py -q`
- `npm run gen:check --workspace=@superstep/sdk && npm run build && npm run lint && npm test`
- Playwright E2E: `frontend/e2e/storage.spec.ts`, `frontend/e2e/storage-shares.spec.ts`, `frontend/e2e/storage-workflow.spec.ts`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/artifacts/PLAN-0023-storage-phase-2.md`
- `.factory-state/artifacts/REV-0394-storage-api-sdk.md`
- `.factory-state/artifacts/QA-0394-storage-api-sdk.md`

## Activity Log

- 2026-12-15: Created `TASK-0405` for Storage Phase 2 Milestone 1D on branch `factory/task-0405-storage-api-sdk`.
- 2026-12-15: Implemented migration `0082_storage_api_tokens`, `sttok_` token CRUD/rotate/revoke, public OpenAPI-typed `/api/v1/storage/collections/{collection_id}/files` routes, Python & TypeScript `StorageClient` SDKs, Studio `StorageTokensPanel`, and EN/VI Handbook updates; verified pytest (`35 passed, 24 skipped` + `5 passed` Studio MCP), Python SDK (`25 passed`), TS SDK + frontend build/lint/test (`121` SDK tests), Zensical EN/VI builds, and Playwright E2E (`5 passed`), and recorded `REV-0394` & `QA-0394`.
- 2026-12-15: Owner approved PR #471 merge after 25/25 CI checks passed; moved `TASK-0405` to `done` and updated `PLAN-0023` Milestone 1D to `Done`.
