# Task

## Metadata

- Project: superstep
- Task ID: TASK-0414
- Title: Add signed-in chat user context injection and Condition node nested dot-path routing
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-17
- Updated: 2026-12-17
- Requirement IDs: REQ-0108
- Depends On: TASK-0413
- Priority: P1
- Size: M

## Objective

Implement signed-in `state.chat` user context injection for Studio and `signed_in` Public Chat runs, and end-to-end nested dot-path support for `Condition` nodes across validation, compilation, Python/TypeScript exports, MCP metadata, Editor UI, docs, and tests.

## Acceptance Criteria

- `ChatSessionService.prepare()` injects `chat` (`{user: {id, name, email, kind: "studio"}, meta: {}}`) when `s.owner` is present, `chat` (`type: "object"`) is declared in `state`, and `chat` is not already set; anonymous and `app` JWT behavior remains unchanged.
- `chat_session_service.py` stays strictly <= 600 lines.
- `Condition` node `field` accepts `field[.key|.0]...` across `templating`, `validator`, `compiler`, `python_export_*`, `typescript_export_*`, `studio_mcp_schemas`, and `editor-config.tsx`.
- New error codes (`CONDITION_FIELD_INVALID`, `CONDITION_FIELD_UNKNOWN`) and UI keys are added identically to `en.json` and `vi.json`.
- Handbook EN/VI docs and `CHANGELOG.md` reflect both upgrades with zero Factory IDs in product files, docs, commits, or PR metadata.
- Backend tests, frontend tests, frontend build, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` all pass.

## Planned Files

- `backend/app/services/chat_token_verifier.py`
- `backend/app/services/chat_session_service.py`
- `backend/app/api/deps.py`
- `backend/app/engine/templating.py`
- `backend/app/engine/issues.py`
- `backend/app/engine/validator.py`
- `backend/app/engine/compiler.py`
- `backend/app/engine/python_export_templates.py`
- `backend/app/engine/python_export_nodes.py`
- `backend/app/engine/typescript_export_templates.py`
- `backend/app/engine/typescript_export_nodes.py`
- `backend/app/engine/studio_mcp_schemas.py`
- `frontend/src/lib/state-refs.ts`
- `frontend/src/components/editor/editor-config.tsx`
- `frontend/src/locales/en.json`
- `frontend/src/locales/vi.json`
- `handbook/docs/{en,vi}/run/chat-third-party-auth.md`, `chat.md`, `guide/nodes.md`
- `CHANGELOG.md`
- `backend/tests/test_chat_user_context.py`, `backend/tests/test_compiler.py`, `backend/tests/test_python_export.py`, `backend/tests/test_typescript_export.py`, `backend/tests/test_studio_mcp.py`, `frontend/src/lib/__tests__/state-refs.test.ts`

## Validation Plan

- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py tests/test_compiler.py tests/test_chat_user_context.py tests/test_chat_sessions.py tests/test_chat_edits.py tests/test_chat_regenerations.py tests/test_chat_user_tokens.py tests/test_public_chat_api.py tests/test_public_chat_runs.py tests/test_public_chat_v1.py tests/test_python_export.py tests/test_typescript_export.py tests/test_trace_events.py tests/test_hitl.py tests/test_chat_trigger_runs.py tests/test_time_travel.py`
- `cd backend && .venv/bin/python -m pytest tests/test_studio_mcp.py`
- `cd frontend && npm test && npm run build`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0108-chat-identity-and-condition-paths.md`
- `.factory-state/artifacts/REV-0403-chat-identity-and-condition-paths.md`
- `.factory-state/artifacts/QA-0403-chat-identity-and-condition-paths.md`

## Activity Log

- 2026-12-17: Allocated `REQ-0108`, `TASK-0414`, `REV-0403`, `QA-0403`; branched `factory/task-0414-chat-identity-and-condition-paths` from `develop`.
- 2026-12-17: Implemented signed-in `state.chat` injection and Condition node nested dot-path routing across engine, exporters, MCP schemas, UI, locales, docs, changelog, and tests; passed backend (188 passed, 33 offline skips; plus 5 Studio MCP HTTP tests), frontend (46 files / 204 tests + build), hygiene, and ID checks; completed `REV-0403` and `QA-0403`; moved `TASK-0414` to `qa`.
- 2026-12-17: Owner approved PR #482 after 25/25 CI checks passed; moved `TASK-0414` to `done` on PR #482.
