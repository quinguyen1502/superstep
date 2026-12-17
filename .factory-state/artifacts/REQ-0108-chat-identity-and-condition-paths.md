# Signed-In Chat User Context and Condition Nested Dot-Paths

## Metadata

- Project: superstep
- Requirement ID: REQ-0108
- Status: Implemented — Approved by Thái Quí Nguyễn, 2026-12-17
- Owner: Thái Quí Nguyễn
- Created: 2026-12-17
- Updated: 2026-12-17
- Source: Owner request to upgrade Superstep so chat-driven workflows (such as expense capture with Workflow Chat + Datasets) work seamlessly without workarounds.

## Objective

Provide signed-in user identity in `state.chat` across Studio Chat and `signed_in` Public Chat runs, and support nested dot-paths in `Condition` nodes across runtime execution, static validation, code exports, Studio Authoring MCP metadata, and the Workflow Editor UI.

## Scope

1. **Signed-in Chat User Context (`state.chat`)**:
   - When a workflow declares a `chat` state field of type `object`, automatically populate `input["chat"] = {"user": {"id": user.id, "name": email or user.id, "email": email, "kind": "studio"}, "meta": {}}` during `ChatSessionService.prepare()` whenever the session has an authenticated Studio owner (`s.owner`).
   - Covers Studio Chat sends, Studio Chat edit/regenerate branches, Public Chat `signed_in` sends, and Public Chat `signed_in` edit/regenerate branches.
   - Preserves anonymous visitor anonymity (no `chat` injection when `s.owner` is `None`), preserves existing `app` JWT identity (`kind: "app"`), and never injects or overwrites `chat` when the `chat` state field is absent or not of type `object`.
2. **Nested Dot-Paths on `Condition` Nodes**:
   - Accept dot-separated object keys and non-negative list indices (`field[.key|.0]...`) in `Condition` node `field` configuration.
   - Enforce validation in the engine validator (`CONDITION_FIELD_MISSING`, `CONDITION_FIELD_INVALID`, `CONDITION_FIELD_UNKNOWN`) and execute path traversal in `compile_workflow`, standalone Python code export (`state_path`), and standalone TypeScript code export (`statePath`).
   - Document Condition dot-paths and `state.chat` conventions in Studio Authoring MCP `capabilities_payload()`.
   - Extend the Workflow Editor `Condition` Data tab to pick the root state field and optionally specify a dot-separated nested path (shown automatically for `object`/`list` roots or existing dotted paths), with live validation feedback and EN/VI locale parity.

## Acceptance Criteria

- Studio Chat and Public Chat `signed_in` sessions (including edit and regenerate revisions) inject `state.chat` with `{user: {id, name, email, kind: "studio"}, meta: {}}` when the workflow declares `chat` (`type: "object"`), while `anonymous` sessions inject no user info and `app` JWT sessions keep `kind: "app"`.
- Workflows without a `chat` field or with a non-`object` `chat` field receive no `chat` input injection.
- `Condition` nodes support both top-level state fields and valid dot-paths (`field.key`, `items.0.status`) in LangGraph execution, Python export, TypeScript export, and static validation (rejecting malformed paths with `CONDITION_FIELD_INVALID` and unknown root fields with `CONDITION_FIELD_UNKNOWN`).
- Workflow Editor inspector shows the optional nested path input for `Condition` nodes when relevant, validates syntax client-side, keeps EN/VI locale keys identical, and passes `npm test` and `npm run build`.
- All backend/frontend tests, `tests/test_layers.py`, `tests/test_api_envelope.py`, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` pass with zero errors and every product file <= 600 lines.

## Related Artifacts

- `.factory-state/tasks/done/TASK-0414-chat-identity-and-condition-paths.md`
