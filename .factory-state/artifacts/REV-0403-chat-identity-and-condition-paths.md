# Code Review: Signed-In Chat User Context and Condition Nested Dot-Paths

## Metadata

- Project: superstep
- Review ID: REV-0403
- Task ID: TASK-0414
- Requirement ID: REQ-0108
- Outcome: approved
- Reviewer: AI Software Factory Review Agent
- Date: 2026-12-17

## Summary

Reviewed the implementation of signed-in `state.chat` user context injection and Condition node nested dot-path routing across backend services, graph engine, Python/TypeScript exporters, Studio Authoring MCP schemas, Workflow Editor UI, EN/VI locales, handbook docs, changelog, and automated tests.

## Findings

- **Blocking findings**: None.
- **Non-blocking observations**:
  - `backend/app/services/chat_session_service.py` stays at 599 lines (<= 600 hygiene limit) and resolves `studio_chat_input` inside `prepare()` when `s.owner` is set and `chat` is an `object` field, avoiding a circular import with `chat_token_verifier.py` (`origin_of`).
  - `templating.py` (`parse_path`, `resolve_path`) serves as the single source of truth for validation and LangGraph runtime execution; Python (`state_path`) and TypeScript (`statePath`) standalone exports enforce identical own-property dictionary and non-negative integer list indexing semantics.
  - All new error codes (`CONDITION_FIELD_INVALID`, `CONDITION_FIELD_UNKNOWN`), UI strings, and handbook docs are present in both English and Vietnamese with identical locale keys.

## Scope & Hygiene Check

- Architecture boundaries (`tests/test_layers.py`): Pass.
- Envelope & EN/VI catalog parity (`tests/test_api_envelope.py`): Pass.
- UI conventions (`DEC-0008`, shadcn/ui + theme tokens + i18n keys): Pass.
- No Factory IDs (`TASK-*`, `REQ-*`, `REV-*`, `QA-*`, `DEC-*`) in product files, docs, or `CHANGELOG.md`.

## Related Artifacts

- `.factory-state/artifacts/REQ-0108-chat-identity-and-condition-paths.md`
- `.factory-state/tasks/done/TASK-0414-chat-identity-and-condition-paths.md`
- `.factory-state/artifacts/QA-0403-chat-identity-and-condition-paths.md`
