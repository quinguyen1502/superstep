# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0394
- Task ID: TASK-0405
- QA Owner: AI Software Factory (advisory; awaiting owner merge review)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: pass

## Validation Scope

Milestone 1D (`TASK-0405`) on `factory/task-0405-storage-api-sdk` against `origin/develop` (`c164ea01`): `0082_storage_api_tokens` migration, scoped `sttok_` token CRUD/rotate/revoke, `/api/v1/storage/collections/{collection_id}/files` endpoints, public OpenAPI contract, Python and TypeScript `StorageClient` SDKs, Studio `StorageTokensPanel` UI, EN/VI Handbook updates, and Playwright E2E coverage.

## Acceptance Criteria Coverage

- Criterion: Migration `0082_storage_api_tokens` creates `storage_api_tokens` with constraints, index, symmetric upgrade/downgrade, and SQLite cascade cleanup.
  - Result: pass
  - Evidence: `tests/test_storage_tokens.py` verified token creation/persistence/rotation/revocation and `0082` SQLite upgrade/downgrade in CI/local SQLite runs.
- Criterion: Scoped `sttok_` endpoints, `Cache-Control: no-store`, body limits, catalog errors, and OpenAPI schema generation pass tests.
  - Result: pass
  - Evidence: Backend pytest (`tests/test_storage_tokens.py`, `test_public_openapi.py`, `test_storage_shares.py`, `test_storage_library.py`, `test_storage_workflow_read.py`, `test_storage_workflow_write.py`, `test_layers.py`, `test_api_envelope.py`) passed `35 passed, 24 skipped` plus `tests/test_studio_mcp.py` passed `5 passed`; `gen_public_openapi.py` and `npm run gen:check --workspace=@superstep/sdk` passed.
- Criterion: Python (`StorageClient` / `AsyncStorageClient`) and TypeScript (`StorageClient`) SDKs map Storage error codes and pass unit tests.
  - Result: pass
  - Evidence: Python SDK (`sdk/python/.venv/bin/python -m pytest tests/test_storage.py tests/test_dataset.py -q`) passed `25 passed`; TypeScript workspace `npm run build && npm run lint && npm test` exited `0` (`sdk/typescript`: `10` test files, `121` tests passed).
- Criterion: Studio `StorageTokensPanel` UI and EN/VI Handbook builds pass E2E and strict doc checks.
  - Result: pass
  - Evidence: Playwright E2E (`e2e/storage-tokens.spec.ts`, `e2e/storage-shares.spec.ts`, `e2e/storage.spec.ts`) passed `5 passed`; Zensical EN and VI strict builds + `check_images.py site` exited `0` (`No issues found`, `all images found`).

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| Backend pytest (`test_storage_tokens.py`, `test_public_openapi.py`, `test_storage_shares.py`, `test_storage_library.py`, `test_storage_workflow_read.py`, `test_storage_workflow_write.py`, `test_layers.py`, `test_api_envelope.py`) | Passed | 35 passed, 24 skipped (PostgreSQL/S3 cases skipped locally without external DB/MinIO) |
| Studio MCP pytest (`tests/test_studio_mcp.py`) | Passed | 5 passed in 7.47s (unsandboxed for local `127.0.0.1` uvicorn fixture) |
| Python SDK pytest (`tests/test_storage.py`, `tests/test_dataset.py`) | Passed | 25 passed in 0.09s via `sdk/python/.venv` |
| `npm run gen:check --workspace=@superstep/sdk` + `npm run build && npm run lint && npm test` | Passed | Exit 0 (`@superstep/sdk`: 10 files / 121 tests passed, `@superstep/react` + `frontend` build, `oxlint`, strict UI class check, locale parity, unit tests) |
| Playwright E2E (`e2e/storage-tokens.spec.ts`, `e2e/storage-shares.spec.ts`, `e2e/storage.spec.ts`) | Passed | 5 passed in 41.7s (unsandboxed for local `config.webServer` and Chrome) |
| Playwright E2E (`e2e/storage-workflow.spec.ts`, `e2e/storage-tokens.spec.ts`) | Passed | 3 passed in 54.3s (unsandboxed; verified scoped `Workflow grants` locator alongside `StorageTokensPanel`) |
| Handbook Zensical EN & VI builds + `check_images.py site` | Passed | EN 3.18s (`No issues found`), VI 2.73s (`No issues found`), `all images found` |

## Gaps And Residual Risk

- External PostgreSQL (`0082` PostgreSQL DDL paths) and MinIO S3 suites (`24` skipped locally) plus full repo CI run on GitHub Actions PR checks.

## QA Decision

pass
