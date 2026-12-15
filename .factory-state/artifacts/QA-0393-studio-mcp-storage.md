# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0393
- Task ID: TASK-0404
- QA Owner: AI Software Factory (advisory; awaiting owner merge review)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: pass

## Validation Scope

Milestone 1C (`TASK-0404`) on `factory/task-0404-studio-mcp-storage` against `origin/develop` (`7ef83bff`): Studio MCP `/mcp/studio` Storage read/write authoring tools, `storage` capability discovery, bounded UTF-8 text validation, workflow grant assignment, OAuth scope enforcement, demo mode protection, and EN/VI copy updates.

## Acceptance Criteria Coverage

- Criterion: `studio_mcp_schemas.py` publishes `storage` capabilities and all 6 non-destructive Storage tools (`24` total tools).
  - Result: pass
  - Evidence: `test_pat_studio_authoring_lifecycle_non_destructive_and_secret_safe` verified all `24` tool schemas, zero delete/remove/revoke tools, and `.md` support in `caps["storage"]["supported_text_extensions"]`.
- Criterion: All 6 Storage MCP tools enforce PAT/OAuth scopes, demo blocking, RBAC isolation, bounded UTF-8 text rules, idempotent `upload_key`, and grant assignment.
  - Result: pass
  - Evidence: `test_studio_mcp_storage_authoring_and_isolation` and `test_demo_visitor_cannot_call_studio_write_tools` verified collection creation/listing, `.md` & `.json` uploads, retry idempotency, conflict 409, `.exe` & oversized rejection, binary `.png` read refusal, `read_write` grant persistence, `studio:read` OAuth write blocking (`OAUTH_SCOPE_REQUIRED`), `DEMO_READ_ONLY`, and cross-user isolation (`STORAGE_COLLECTION_NOT_FOUND`).
- Criterion: Layering, envelope, regression suites, frontend build/lint/test, and Factory hygiene pass cleanly.
  - Result: pass
  - Evidence: Backend pytest passed `33 passed, 16 skipped`; `npm run build && npm run lint && npm test` passed (exit 0); `factory validate --only hygiene` and `factory ids check --ref origin/develop` passed.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| Backend pytest (`tests/test_studio_mcp.py`, `test_oauth_mcp.py`, `test_layers.py`, `test_api_envelope.py`, `test_storage_library.py`, `test_storage_workflow_write.py`, `test_storage_shares.py`) | Passed | 33 passed, 16 skipped (unsandboxed for local `127.0.0.1` uvicorn MCP fixture; external Postgres/S3 cases skipped locally) |
| `npm run build && npm run lint && npm test` | Passed | Build (`@superstep/sdk`, `@superstep/react`, `frontend` + widget) + `oxlint` + `check-ui-classes.mjs --strict` + locale parity + Vitest (`45` frontend / `3` react / `9` sdk test files) |
| `factory validate --only hygiene` | Passed | Executed post-artifact creation |
| `factory ids check --ref origin/develop` | Passed | Executed post-artifact creation |

## Gaps And Residual Risk

- External Postgres and MinIO S3 suites (`16` skipped locally) plus full repo Playwright & backend CI run on GitHub Actions PR checks.

## QA Decision

pass
