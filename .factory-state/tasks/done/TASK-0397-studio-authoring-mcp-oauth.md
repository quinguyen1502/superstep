# Task

## Metadata

- Project: superstep
- Task ID: TASK-0397
- Title: Add Studio Authoring MCP endpoint with PAT and OAuth 2.1 (PKCE + DCR + consent UI)
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-08
- Updated: 2026-12-08
- Priority: P1
- Size: L
- Requirement IDs: REQ-0070
- Architecture IDs: DEC-0008, DEC-0009, DEC-0061

## Objective

Implement Direction A (PR 2 of 2):
1. Add OAuth 2.1 with PKCE (`S256`), Dynamic Client Registration (RFC 7591), Authorization Server Metadata (RFC 8414), Protected Resource Metadata (RFC 9728), token revocation (RFC 7009), Alembic migration `0079_mcp_oauth`, consent UI at `/oauth/authorize`, and Connected AI Apps management (list + revoke) in Settings → Access tokens so web connectors (ChatGPT, Claude Web) and desktop/CLI clients can authenticate securely.
2. Add a Studio Authoring MCP server at `/mcp/studio` (Streamable HTTP stateless JSON) accepting both `pat_…` (Personal Access Tokens) and `oat_…` (OAuth 2.1 access tokens) with RFC 9728 `WWW-Authenticate` 401 discovery headers, RBAC + OAuth scope enforcement (`studio:read`, `studio:write`), demo read-only guards, and 18 non-destructive tools for reading/discovering workflows, templates, datasets, tests, and read-only resource metadata, as well as authoring workflows, workflow tests, dataset schemas/rows, and workflow dataset grants.
3. Extend `superstep mcp --studio` in the Python CLI stdio bridge, add `StudioMcpCard` + client snippets in Settings, update dev/nginx proxies (`vite.config.ts`, `nginx.conf.template`, `static.py`), add EN/VI locales & Handbook docs, and verify via backend, CLI, frontend, Playwright E2E, and visual screenshot checks.

## Acceptance Criteria

- Alembic migration `0079_mcp_oauth` creates `oauth_clients`, `oauth_codes`, and `oauth_tokens` on SQLite and PostgreSQL and cleanly reverses on downgrade; `UserDataRepository.purge` removes user OAuth codes/tokens.
- OAuth metadata (`/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp/studio`, `/.well-known/oauth-authorization-server`), DCR (`/api/oauth/register`), token issuance/refresh (`/api/oauth/token`), revocation (`/api/oauth/revoke`), consent API (`/api/oauth/authorize/info`, `/api/oauth/authorize/decision`), and connected apps management (`/api/me/oauth-apps`, `/api/me/oauth-apps/{grant_id}`) enforce PKCE `S256`, exact registered redirect URIs (https or loopback only), single-use authorization codes, refresh token rotation, and demo read-only refusal.
- `/mcp/studio` returns `401` with RFC 9728 `WWW-Authenticate` when unauthenticated, authenticates `pat_…` and `oat_…`, enforces OAuth scopes (`OAUTH_SCOPE_REQUIRED`) and existing RBAC/demo guards, exposes all 18 non-destructive Studio tools via the official `mcp` Python SDK, and never leaks decrypted credentials, MCP secrets, or API keys.
- `superstep mcp --studio` bridges `/mcp/studio` cleanly over stdio without workflow arguments or `X-Superstep-Workflow`.
- `/oauth/authorize` consent UI, Settings Studio MCP connection card, and Connected AI Apps list + exact-name `useConfirmDelete` revocation follow `docs/ui-conventions.md`, keep every file under 600 lines, and maintain full EN/VI locale parity (`locales.test.ts`, `test_api_envelope.py`, `test_layers.py`).
- All backend (`test_oauth_mcp.py`, `test_studio_mcp.py`, `test_mcp_server.py`, `test_mcp_pat.py`, `test_layers.py`, `test_api_envelope.py`, `test_paas_deploy.py`), CLI (`test_cli_mcp.py`), frontend (`npm run lint && npm test && npm run build`), Playwright E2E (`studio-mcp-oauth.spec.ts`, `alignment.spec.ts`), handbook strict build, and Factory hygiene/ID checks pass.

## Validation Plan

- `cd backend && .venv/bin/python -m pytest -q tests/test_oauth_mcp.py tests/test_studio_mcp.py tests/test_mcp_server.py tests/test_mcp_pat.py tests/test_layers.py tests/test_api_envelope.py tests/test_paas_deploy.py`
- `cd sdk/python && ../../backend/.venv/bin/python -m pytest -q tests/test_cli_mcp.py`
- `npm run lint && npm test && npm run build`
- UI convention colour/hex grep checks (`docs/ui-conventions.md`)
- `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run e2e -- studio-mcp-oauth.spec.ts alignment.spec.ts`
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Prior PR 1: `.factory-state/tasks/done/TASK-0396-workflow-library-upgrade.md`
- MCP Requirement & Decision: `.factory-state/artifacts/REQ-0070-workflows-as-mcp-tools.md`, `.factory-state/decisions/DEC-0061-workflows-as-mcp-tools.md`
- UI Conventions: `docs/ui-conventions.md` (`DEC-0008`)
- Backend Architecture: `docs/backend-architecture.md` (`DEC-0009`)
- Review: `.factory-state/artifacts/REV-0386-TASK-0397-studio-authoring-mcp-oauth.md`
- QA: `.factory-state/artifacts/QA-0386-TASK-0397-studio-authoring-mcp-oauth.md`

## Activity Log

- 2026-12-08: Owner requested Studio Authoring MCP (`/mcp/studio`) with PAT + full OAuth 2.1 (PKCE + consent UI + DB migration) for connecting ChatGPT / Claude Web / Claude Code / Cursor / Gemini CLI to set up workflows and datasets.
- 2026-12-08: Allocated `TASK-0397`, `REV-0386`, `QA-0386` after merging PR #459 (`TASK-0396`).
- 2026-12-08: Implemented OAuth 2.1 + PKCE + DCR (`0079_mcp_oauth`), `/mcp/studio` Studio Authoring MCP server, `superstep mcp --studio`, `/oauth/authorize` consent UI, Settings `StudioMcpCard` + Connected AI Apps management, EN/VI locales & Handbook docs; completed `REV-0386` and `QA-0386` checks and moved task to `qa`.
- 2026-12-08: Applied UI polish moving client tabs into unified `CodeBlockHeader`, fixed SQLite downgrade transaction guard in `0079_mcp_oauth`, and moved task to `done` following owner approval for PR #460.
