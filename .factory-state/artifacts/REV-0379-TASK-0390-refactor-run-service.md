# Review

## Metadata

- Project: superstep
- Review ID: REV-0379
- Task ID: TASK-0390
- Reviewer: Codex Review Agent
- Created: 2026-12-03
- Updated: 2026-12-03
- Outcome: approved for QA

## Review Scope

- Decomposed `backend/app/services/run_service.py` (1,146 -> 332 lines) into cohesive acyclic service modules:
  - `backend/app/services/run_plan.py` (181 lines)
  - `backend/app/services/run_waits.py` (312 lines)
  - `backend/app/services/run_history.py` (198 lines)
  - `backend/app/services/run_execution.py` (424 lines)
- Added unit tests: `backend/tests/test_run_plan.py`
- Updated hygiene exemption list: `.factory-state/hygiene.yaml` (removed `backend/app/services/run_service.py` from `max_file_lines_skip_paths`)

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0390-refactor-run-service.md`
- `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- `.factory-state/standards/architecture.md`
- `.factory-state/standards/coding.md`
- `docs/backend-architecture.md` (`DEC-0009`)

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- Remaining grandfathered backend modules in `.factory-state/hygiene.yaml` (`backend/app/engine/*`, `backend/app/repositories/dataset_rows.py`, `backend/app/services/telemetry.py`, `sdk/python/src/superstep/cli/backup.py`) remain tracked for subsequent refactoring PRs.

## Standards And Architecture Alignment

- **Module cohesion and size**: Every `run_*.py` service module is 181–424 lines, well below the 600-line `hygiene.yaml` limit with no skip-list entry needed for `run_service.py`.
- **Layer boundaries**: `tests/test_layers.py` passes cleanly; dependency DAG flows downward (`run_service` -> `run_waits`/`run_history`/`run_execution` -> `run_plan`), preserving `get_logger("runs")`, existing re-exports (`RunPlan`, `RESPONSE_MAX`, `error_event`, `human_response`, `code_runtime_of`, `CANCEL_API`, `FENCED`, `RESUME_KEYS`), and `RunService` delegating method contracts for callers and monkeypatched tests.

## Validation Review

- Verified `tests/test_layers.py`, `tests/test_api_envelope.py`, `tests/test_run_plan.py`, `tests/test_deferred.py`, `tests/test_effectively_once.py`, and 29 additional run lifecycle/HITL/browser/chat/dataset-runtime pytest suites, plus `factory validate --only hygiene` and `factory ids check --ref origin/develop`.

## Assumptions

- Target integration branch is `develop`.

## Required Follow-Up

- None for this PR. Proceed to QA sign-off and await owner merge approval.

## Review Decision

Approved for QA.
