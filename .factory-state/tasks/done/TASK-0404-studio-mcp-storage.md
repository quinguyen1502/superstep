# Task

## Metadata

- Project: superstep
- Task ID: TASK-0404
- Title: Add Studio MCP Storage authoring tools
- Status: todo
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Requirement IDs: REQ-0106
- Phase: Milestone 1C (PLAN-0023)
- Priority: P1
- Size: M

## Objective

Extend the non-destructive Studio Authoring MCP server (`/mcp/studio`) with Storage tools for listing collections, listing/searching files, reading bounded UTF-8 text files, creating collections, uploading bounded UTF-8 text files (`.txt`, `.csv`, `.md`, `.json`), and granting workflows access (`read`, `write`, `read_write`) to collections.

## Acceptance Criteria

- `studio_mcp_schemas.py` adds `storage` capability metadata (node operations, agent operations, grant permissions, supported extensions) and 6 non-destructive tools (`studio_list_storage_collections`, `studio_list_storage_files`, `studio_read_storage_file`, `studio_create_storage_collection`, `studio_upload_storage_text_file`, `studio_grant_storage_workflow`) for 24 total tools.
- `StudioMcpService` and `deps.studio_mcp_service()` execute all 6 tools cleanly under `studio:read` / `studio:write` OAuth & PAT scope checks, demo-mode write blocking (`DEMO_READ_ONLY`), `RESOURCES_MANAGE` + team/owner visibility enforcement, bounded UTF-8 `.txt`/`.csv`/`.md`/`.json` encoding/decoding, and optional idempotent `upload_key`.
- `backend/tests/test_studio_mcp.py` verifies all 24 tools, full Storage MCP lifecycle, error cases (binary/unsupported extensions, oversized content, missing collection/file), OAuth `studio:read` scope enforcement on write tools, demo visitor blocking, and cross-user isolation.
- Backend pytest (`test_studio_mcp.py`, `test_layers.py`, `test_api_envelope.py`, `test_storage_*.py`), frontend build/lint/vitest (if locales updated), Factory hygiene, and CI pass cleanly.

## Validation Plan

- `cd backend && .venv/bin/python -m pytest tests/test_studio_mcp.py tests/test_layers.py tests/test_api_envelope.py tests/test_storage_library.py tests/test_storage_workflow_write.py tests/test_storage_shares.py -q`
- `npm run build && npm run lint && npm test` (if locales updated)
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/artifacts/PLAN-0023-storage-phase-2.md`
- `.factory-state/artifacts/REV-0393-studio-mcp-storage.md`
- `.factory-state/artifacts/QA-0393-studio-mcp-storage.md`

## Activity Log

- 2026-12-15: Created `TASK-0404` for Storage Phase 2 Milestone 1C (Studio MCP Storage tools) on branch `factory/task-0404-studio-mcp-storage`.
- 2026-12-15: Added 6 non-destructive Storage tools and `storage` capability metadata in `studio_mcp_schemas.py` (`24` tools), implemented bounded text handlers in `studio_mcp_service.py` wired with `storage_runtime_service` in `deps.py`, updated `studioMcp`/`oauthAuth` EN & VI locale copy, and added comprehensive tests in `test_studio_mcp.py`. Verified backend pytest (`33 passed, 16 skipped`) and `npm run build && npm run lint && npm test` (exit 0). Recorded `REV-0393` and `QA-0393` and moved `TASK-0404` to `qa`.
- 2026-12-15: Owner approved PR #470 (`24/24` CI checks passed). Moved `TASK-0404` to `done` on the same PR for squash-merge into `develop`.
