# QA Record: Signed-In Chat User Context and Condition Nested Dot-Paths

## Metadata

- Project: superstep
- QA ID: QA-0403
- Task ID: TASK-0414
- Requirement ID: REQ-0108
- Outcome: pass
- QA Owner: AI Software Factory QA Agent
- Date: 2026-12-17

## Acceptance Criteria Verification

1. **Signed-in chat user context injection (`state.chat`)**:
   - **Verified** in `backend/tests/test_chat_user_context.py`:
     - Studio Chat injects `state.chat = {"user": {"id", "name", "email", "kind": "studio"}, "meta": {}}` when `chat` (`type: "object"`) is declared, and templates such as `{{state.chat.user.name}}` / `{{state.chat.user.email}}` render it across initial sends, edit branches, and regenerate branches.
     - Public Chat `signed_in` injects the signed-in visitor's identity (distinct from the workflow owner) across sends and edit branches.
     - Public Chat `anonymous` leaves `chat` unset; workflows without `chat` or with non-`object` `chat` leave `chat` unset; existing `app` JWT tests in `test_chat_user_tokens.py` continue to pass with `kind: "app"`.
2. **Nested dot-paths on `Condition` nodes**:
   - **Verified** in `backend/tests/test_compiler.py`, `backend/tests/test_python_export.py`, `backend/tests/test_typescript_export.py`, `backend/tests/test_studio_mcp.py`, and `frontend/src/lib/__tests__/state-refs.test.ts`:
     - Static validation accepts valid dotted paths (`parsed.route`, `parsed.nested.status`, `items.0.kind`, `chat.user.kind`) and rejects empty (`CONDITION_FIELD_MISSING`), malformed (`CONDITION_FIELD_INVALID`), and missing root (`CONDITION_FIELD_UNKNOWN`) paths.
     - LangGraph runtime routes on nested booleans, strings, array element keys, missing keys with `default`, and raises `ValueError` without `default`.
     - Python (`state_path`) and TypeScript (`statePath`) exports emit safe traversal helpers while preserving direct lookup for top-level fields.
     - Studio Authoring MCP `studio_get_capabilities` exposes `condition_paths` and `chat_context` conventions.
     - Frontend `isValidStatePath` unit tests and Condition Data tab UI compile cleanly.

## Validation Commands & Observed Results

- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py tests/test_compiler.py tests/test_chat_user_context.py tests/test_chat_sessions.py tests/test_chat_edits.py tests/test_chat_regenerations.py tests/test_chat_user_tokens.py tests/test_public_chat_api.py tests/test_public_chat_runs.py tests/test_public_chat_v1.py tests/test_python_export.py tests/test_typescript_export.py tests/test_trace_events.py tests/test_hitl.py tests/test_chat_trigger_runs.py tests/test_time_travel.py`
  - Result: **188 passed, 33 skipped** (33 Deno runtime / S3 skips expected offline without Deno cache).
- `cd backend && .venv/bin/python -m pytest tests/test_studio_mcp.py`
  - Result: **5 passed** (run unsandboxed because Streamable HTTP test binds a local TCP port).
- `cd frontend && npm test && npm run build`
  - Result: **46 passed** test files (**204 passed** tests); `tsc -b`, `vite build`, and widget build succeeded.
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
  - Result: **Passed** (`backend/app/services/chat_session_service.py` is 599 lines).
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`
  - Result: **Passed** (unique IDs across working tree and `origin/develop`).

## Gaps & Residual Risk

- Local host runs skip Deno runtime execution in `test_typescript_export.py` (covered by GitHub Actions CI where Deno is installed).
- Live interactive inspection of the Editor Condition nested-path input relies on `npm test` + `tsc -b` + Vite build plus backend parity tests; CI will run full backend, frontend, and e2e suites on the PR.

## Related Artifacts

- `.factory-state/artifacts/REQ-0108-chat-identity-and-condition-paths.md`
- `.factory-state/tasks/done/TASK-0414-chat-identity-and-condition-paths.md`
- `.factory-state/artifacts/REV-0403-chat-identity-and-condition-paths.md`
