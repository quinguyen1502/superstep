# Task

## Metadata

- Project: superstep
- Task ID: TASK-0390
- Title: Decompose RunService into cohesive modules under the 600-line budget
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-03
- Updated: 2026-12-03
- Priority: P2
- Size: M
- Architecture IDs: DEC-0104, DEC-0009

## Objective

Decompose `backend/app/services/run_service.py` (1,146 lines) into cohesive service modules strictly under the 600-line hygiene budget (`run_plan.py`, `run_waits.py`, `run_history.py`, `run_execution.py`, and slim `run_service.py`) with zero behavior or caller changes, add unit tests for `run_plan` helpers, and remove `backend/app/services/run_service.py` from `.factory-state/hygiene.yaml` `max_file_lines_skip_paths`.

## Acceptance Criteria

- `backend/app/services/run_service.py` and every extracted module (`run_plan.py`, `run_waits.py`, `run_history.py`, `run_execution.py`) stay strictly under 600 lines (targeting <=400 lines) with clean acyclic imports and zero `api`/`fastapi` imports (`tests/test_layers.py`).
- All existing public/private re-exports and `RunService` method signatures remain intact for callers and tests.
- `.factory-state/hygiene.yaml` removes `backend/app/services/run_service.py` from `max_file_lines_skip_paths`.
- `backend/tests/test_run_plan.py` verifies `error_event`, `normalise_event`, `human_response`, `request_node`, `approval_node`, `follow_up_wait`, `code_runtime_of`, `parse_steps`, `parse_until`, and `child_value`.
- Backend layer, envelope, run lifecycle pytest suites, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` all pass.

## Validation Plan

- `wc -l backend/app/services/run_plan.py backend/app/services/run_waits.py backend/app/services/run_history.py backend/app/services/run_execution.py backend/app/services/run_service.py`
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py tests/test_run_plan.py tests/test_services.py tests/test_run_bus.py tests/test_run_one_step.py tests/test_run_usage.py tests/test_hitl.py tests/test_inbox.py tests/test_resume_recovery.py tests/test_deferred.py tests/test_effectively_once.py tests/test_workflow_tool_runs.py tests/test_workflow_tool_template.py tests/test_workflow_tool_trace.py tests/test_agent_workflow_tools.py tests/test_child_run_approvals.py tests/test_live_run_history.py tests/test_telemetry.py tests/test_spans.py tests/test_time_travel.py tests/test_browser_approval_recovery.py tests/test_browser_run_sessions.py tests/test_browser_runtime.py tests/test_public_chat_runs.py tests/test_chat_sessions.py tests/test_chat_trigger_runs.py tests/test_chat_attachment_runs.py tests/test_dataset_runtime.py tests/test_dataset_relation_runtime.py tests/test_triggers.py tests/test_code_subprocess.py tests/test_log_correlation.py tests/test_validation_messages.py`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Hygiene configuration: `.factory-state/hygiene.yaml`
- Sync & hygiene decision: `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- Backend architecture: `docs/backend-architecture.md` (`DEC-0009`)
- Architecture standard: `.factory-state/standards/architecture.md`
- Review: `.factory-state/artifacts/REV-0379-TASK-0390-refactor-run-service.md`
- QA: `.factory-state/artifacts/QA-0379-TASK-0390-refactor-run-service.md`

## Activity Log

- 2026-12-03: Owner approved proceeding with PR 4b (`run_service.py` decomposition).
- 2026-12-03: Allocated `TASK-0390`, `REV-0379`, `QA-0379`, created branch `factory/task-0390-refactor-run-service` from `develop`, and prepared task definition in `todo/`.
- 2026-12-03: Passed `factory ready` and moved `TASK-0390` to `doing/` to begin `RunService` decomposition.
- 2026-12-03: Decomposed `run_service.py` (1,146 -> 332 lines) into cohesive modules (`run_plan.py` 181, `run_waits.py` 312, `run_history.py` 198, `run_execution.py` 424 lines), added `backend/tests/test_run_plan.py`, removed `run_service.py` from `.factory-state/hygiene.yaml` `max_file_lines_skip_paths`, verified layer/envelope/lifecycle pytest suites and Factory hygiene, and moved `TASK-0390` to `review` (`REV-0379`, `QA-0379`).
- 2026-12-03: Owner approved PR #451 merge; moved `TASK-0390` to `done` and updated `QA-0379` (`passed to done`) for single-commit squash merge into `develop`.
