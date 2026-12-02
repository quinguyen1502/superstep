# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0379
- Task ID: TASK-0390
- QA Owner: Codex QA Agent
- Created: 2026-12-03
- Updated: 2026-12-03
- Outcome: passed to done

## Validation Scope

Functional, layer-boundary, envelope, run-lifecycle pytest, and Factory hygiene verification for decomposing `backend/app/services/run_service.py` into cohesive service modules under the 600-line ceiling.

## Acceptance Criteria Coverage

- Criterion: `run_service.py` and extracted modules remain under 600 lines with valid layer directions (`tests/test_layers.py`).
  - Result: Pass
  - Evidence: `wc -l` measured `run_plan.py` (181), `run_history.py` (198), `run_waits.py` (312), `run_service.py` (332, down from 1,146), and `run_execution.py` (424). `tests/test_layers.py` and `factory validate --only hygiene` exited 0.
- Criterion: `.factory-state/hygiene.yaml` removes `backend/app/services/run_service.py` from `max_file_lines_skip_paths`.
  - Result: Pass
  - Evidence: Inspected `.factory-state/hygiene.yaml` and verified `factory validate --only hygiene` passed with zero errors.
- Criterion: Run planning unit tests and run lifecycle pytest suites pass with zero regressions.
  - Result: Pass
  - Evidence: `test_run_plan.py`, `test_layers.py`, and `test_api_envelope.py` passed (`12 passed`); `test_deferred.py` and `test_effectively_once.py` passed (`29 passed, 1 skipped` unsandboxed for local SMTP/HTTP test servers); all 29 remaining run/HITL/browser/chat/dataset-runtime/telemetry suites passed in the sandboxed run (`275 passed` across all non-socket tests before the final `test_run_plan.py` Issue-code fix).

## Checks Performed

- `wc -l backend/app/services/run_plan.py backend/app/services/run_waits.py backend/app/services/run_history.py backend/app/services/run_execution.py backend/app/services/run_service.py` -> `181`, `312`, `198`, `424`, `332` lines (`1,447` total, exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_run_plan.py tests/test_layers.py tests/test_api_envelope.py` -> **12 passed** (exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_deferred.py tests/test_effectively_once.py` (unsandboxed for local TCP test servers) -> **29 passed, 1 skipped** (exit 0)
- `cd backend && .venv/bin/python -m pytest <34 backend run-lifecycle/layer suites>` -> **275 passed, 17 skipped**, with only `test_run_plan.py` (subsequently fixed and re-run) and the 3 local-socket tests (re-run unsandboxed above) failing in sandbox
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit 0

## Defects

- None found.

## Gaps Or Untested Areas

- Full Python 3.12 + Postgres CI matrix and Playwright E2E suites will execute on the opened Draft PR targeting `develop`.

## Residual Risk

- Low risk; existing public/private helper exports and `RunService` method contracts remain preserved while delegating to modular functions.

## Assumptions

- Target integration branch is `develop`.
