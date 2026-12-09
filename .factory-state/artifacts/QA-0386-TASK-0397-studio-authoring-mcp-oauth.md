# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0386
- Task ID: TASK-0397
- QA Owner: QA Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: passed to done

## Validation Scope

Verification of Studio Authoring MCP (`/mcp/studio`), OAuth 2.1 + PKCE + DCR (`0079_mcp_oauth`), Python CLI `--studio` mode, OAuth consent UI (`/oauth/authorize`), Settings Studio MCP setup card & Connected AI Apps revocation, EN/VI locales, and bilingual Handbook docs.

## Acceptance Criteria Coverage

- Criterion: Migration `0079_mcp_oauth` adds `oauth_clients`, `oauth_codes`, `oauth_tokens`, reverses cleanly, and `UserDataRepository.purge` deletes user OAuth rows.
  - Result: Pass
  - Evidence: `tests/test_oauth_mcp.py::test_migration_0079_mcp_oauth_upgrades_and_downgrades` and `test_oauth_revoke_endpoint_and_user_purge` verified upgrade/downgrade and purge removal.
- Criterion: OAuth 2.1 metadata, DCR, PKCE `S256`, redirect validation, refresh rotation, token revocation, consent API, and connected apps management work and block demo visitors.
  - Result: Pass
  - Evidence: `tests/test_oauth_mcp.py` verified protected resource & authorization server metadata, DCR redirect checks, consent approve/deny paths, PKCE verifier checks, single-use codes, refresh token family rotation + replay invalidation, RFC 7009 revoke, `/api/me/oauth-apps` list/delete, and `DEMO_READ_ONLY` enforcement.
- Criterion: `/mcp/studio` authenticates `pat_…` and `oat_…`, emits RFC 9728 `WWW-Authenticate` on `401`, enforces scopes and RBAC/demo checks, exposes 18 non-destructive tools without secret leakage, and sets `allow_delete=False` on dataset grants.
  - Result: Pass
  - Evidence: `tests/test_studio_mcp.py` ran live `uvicorn` + official `mcp` `streamable_http_client` roundtrips exercising all 18 tools, cross-user RBAC refusal, `studio:read` write rejection (`OAUTH_SCOPE_REQUIRED`), secret redaction, `allow_delete=False` assertion, and `DEMO_READ_ONLY` refusal.
- Criterion: `superstep mcp --studio` routes MCP over stdio without workflow args or `X-Superstep-Workflow`.
  - Result: Pass
  - Evidence: `sdk/python/tests/test_cli_mcp.py` (`9 passed`) verified CLI flag validation and stdio-to-`/mcp/studio` roundtrip.
- Criterion: Consent UI, Settings Studio MCP & Connected AI Apps UI, EN/VI locales, layer boundaries, alignment, handbook builds, and Factory hygiene pass.
  - Result: Pass
  - Evidence: `npm run lint && npm test && npm run build` (`45 files, 201 tests`), color greps (`CLEAN`), Playwright E2E (`studio-mcp-oauth.spec.ts` + `alignment.spec.ts`: `9 passed`), desktop light/dark visual screenshot inspection, EN/VI Handbook builds (`No issues found`, `all images found`), and Factory checks all exited `0`.

## Checks Performed

- `cd backend && .venv/bin/python -m pytest -q tests/test_dataset_formula_persistence.py tests/test_dataset_relations.py tests/test_storage_library.py tests/test_storage_workflow_read.py tests/test_oauth_mcp.py -k "migration"` -> **5 passed, 4 skipped** (SQLite migration downgrade guard suite passed after adding SQLite pre-DDL transaction start in `0079_mcp_oauth`)
- `cd backend && .venv/bin/python -m pytest -q tests/test_oauth_mcp.py tests/test_studio_mcp.py tests/test_mcp_server.py tests/test_mcp_pat.py tests/test_layers.py tests/test_api_envelope.py tests/test_paas_deploy.py` -> **33 passed** (13.59s, exit 0)
- `cd sdk/python && PYTHONPATH=src ../../backend/.venv/bin/python -m pytest -q tests/test_cli_mcp.py` -> **9 passed** (1.35s, exit 0)
- `cd frontend && npm run lint && npm test && npm run build` -> exit 0 (`oxlint` 0 errors, `lint:ui` no hits, 45 Vitest files / 201 tests passed, Vite SPA + widget builds succeeded)
- UI convention color/hex grep across touched frontend files -> `CLEAN`, exit 0
- `cd frontend && STUDIO_MCP_SHOTS_DIR="..." PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run e2e -- studio-mcp-oauth.spec.ts alignment.spec.ts` -> **9 passed** (57.1s, exit 0)
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site` -> `No issues found`, `all images found`, exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit 0

## Defects

- Fixed missing `AUTH_REQUIRED` code name and per-lifespan `StreamableHTTPSessionManager` initialization in `studio_mcp_server.py`.
- Aligned `OAuthAuthorize.tsx` field names (`redirect_host`, `redirect_to`) with `OAuthService` API responses and removed non-existent `Alert variant="info"`.
- Updated `studio-mcp-oauth.spec.ts` snippet expectation for Codex `--studio` CLI TOML config.
- Moved client switcher tabs into unified `CodeBlockHeader` in `studio-mcp-card.tsx` per owner UI feedback.
- Added SQLite transaction start (`DELETE ... WHERE false`) before DDL drops in `0079_mcp_oauth.py` `downgrade()` so earlier downgrade guard tests roll back cleanly.

## Gaps Or Untested Areas

- Full Playwright suite outside `studio-mcp-oauth.spec.ts` / `alignment.spec.ts` and remaining unrelated backend test modules will run on GitHub Actions CI for the Draft PR.

## Residual Risk

- Low risk: existing `/mcp` workflow-token MCP behavior and PAT behavior remain covered and unchanged (`test_mcp_server.py`, `test_mcp_pat.py` passed alongside `test_studio_mcp.py`).

## Assumptions

- Approved by owner and promoted Ready to merge into `develop` once CI checks pass.
