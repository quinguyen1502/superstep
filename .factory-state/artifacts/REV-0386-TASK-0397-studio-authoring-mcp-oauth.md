# Review

## Metadata

- Project: superstep
- Review ID: REV-0386
- Task ID: TASK-0397
- Reviewer: Review Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: approved for QA

## Review Scope

- OAuth 2.1 schema, models, repository, purge hook, errors, service, and HTTP discovery/consent/token routes:
  - `backend/app/migrations/versions/0079_mcp_oauth.py`
  - `backend/app/models/oauth.py`, `backend/app/models/__init__.py`
  - `backend/app/repositories/oauth.py`, `backend/app/repositories/__init__.py`, `backend/app/repositories/user_data.py`
  - `backend/app/services/oauth_service.py`, `backend/app/api/routes/oauth.py`, `backend/app/api/routes/__init__.py`
  - `backend/app/core/errors.py`, `docs/api-errors.md`
- Studio Authoring MCP server (`/mcp/studio`), lifespan mount, proxies, and engine schemas:
  - `backend/app/engine/studio_mcp_schemas.py`, `backend/app/services/studio_mcp_service.py`
  - `backend/app/api/studio_mcp_server.py`, `backend/app/api/deps.py`, `backend/app/main.py`, `backend/app/api/static.py`
  - `frontend/vite.config.ts`, `frontend/nginx.conf.template`
- CLI stdio bridge (`superstep mcp --studio`) and locales:
  - `sdk/python/src/superstep/cli/mcp_bridge.py`, `sdk/python/src/superstep/cli/locales/en.json`, `sdk/python/src/superstep/cli/locales/vi.json`, `sdk/python/tests/test_cli_mcp.py`
- Frontend OAuth consent UI, Settings Studio MCP setup + Connected AI Apps management, locales, and Handbook docs:
  - `frontend/src/pages/OAuthAuthorize.tsx`, `frontend/src/App.tsx`
  - `frontend/src/lib/studio-mcp.ts`, `frontend/src/components/studio-mcp-card.tsx`, `frontend/src/pages/settings/TokensSection.tsx`
  - `frontend/src/locales/en.json`, `frontend/src/locales/vi.json`
  - `handbook/docs/en/run/mcp-server.md`, `handbook/docs/vi/run/mcp-server.md`
- Tests:
  - `backend/tests/test_oauth_mcp.py`, `backend/tests/test_studio_mcp.py`, `frontend/e2e/studio-mcp-oauth.spec.ts`

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0397-studio-authoring-mcp-oauth.md`
- `.factory-state/artifacts/REQ-0070-workflows-as-mcp-tools.md`
- `.factory-state/decisions/DEC-0061-workflows-as-mcp-tools.md`
- `docs/ui-conventions.md` (`DEC-0008`)
- `docs/backend-architecture.md` (`DEC-0009`)

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- Unauthenticated `/mcp/studio` responses initially raised uncatalogued `AUTH_TOKEN_REQUIRED`, and `StudioMcpApp` instantiated `StreamableHTTPSessionManager` in `__init__` rather than per lifespan; both were caught during testing and fixed (`AUTH_REQUIRED` + per-lifespan session manager matching `McpApp`).

## Standards And Architecture Alignment

- **Layering & Envelope (`DEC-0009`)**: `studio_mcp_schemas.py` lives strictly in `engine/`, `OAuthService` and `StudioMcpService` live in `services/` without FastAPI/MCP imports, RFC OAuth protocol endpoints return standard OAuth JSON (`JSONResponse`), and Studio UI endpoints return standard API envelopes (`tests/test_layers.py`, `tests/test_api_envelope.py` pass).
- **Security & Non-Destructive Safety**: `/mcp/studio` omits all delete tools, forces `allow_delete=False` on dataset grants, strips raw credential secrets in `studio_list_resources`, enforces `studio:read` / `studio:write` scopes, isolates users via RBAC, and refuses public demo write/consent operations (`DEMO_READ_ONLY`). OAuth 2.1 enforces PKCE `S256`, HTTPS/loopback-only exact redirect URIs, single-use authorization codes, refresh token family rotation, and `UserDataRepository.purge` cleanup.
- **Module Size & Hygiene**: All modified and newly created files are strictly under 600 lines (largest new code file `oauth_service.py`: 400 lines). `factory validate --only hygiene` and `factory ids check --ref origin/develop` exit `0`.
- **UI Conventions (`docs/ui-conventions.md`, `DEC-0008`)**:
  - [x] Uses shadcn `Card`, `Button`, `Badge`, `Alert`, `Input`, `Label`, and `useConfirmDelete` (exact client-name confirmation on `/api/me/oauth-apps/{id}` DELETE).
  - [x] Zero hard-coded hex or raw palette Tailwind classes across all touched frontend files.
  - [x] Identical keys in `en.json` and `vi.json` (`locales.test.ts` passes cleanly).
  - [x] `npm run lint && npm test && npm run build` and `e2e/studio-mcp-oauth.spec.ts` + `e2e/alignment.spec.ts` (9 passed) verified in light and dark desktop modes.

## Validation Review

- Backend full targeted suite (`33 passed` across `test_oauth_mcp.py`, `test_studio_mcp.py`, `test_mcp_server.py`, `test_mcp_pat.py`, `test_layers.py`, `test_api_envelope.py`, `test_paas_deploy.py`), Python SDK CLI tests (`9 passed`), frontend lint/unit/build (`45 files, 201 tests`), Playwright E2E (`9 passed`), EN/VI Handbook builds + image check, and Factory hygiene/ID checks all pass cleanly.

## Review Decision

Approved for QA.
