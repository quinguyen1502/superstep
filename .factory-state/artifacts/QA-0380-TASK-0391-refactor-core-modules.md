# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0380
- Task ID: TASK-0391
- QA Owner: Codex QA Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: passed to done

## Validation Scope

Functional, layer-boundary, API envelope, agent runtime, telemetry, dataset repository, Python CLI, and Factory hygiene verification for decomposing `dataset_rows.py`, `telemetry.py`, `agents.py`, and `backup.py` under the 600-line limit.

## Acceptance Criteria Coverage

- Criterion: All 4 refactored modules and 6 sibling modules remain strictly under 600 lines with valid layer boundaries (`tests/test_layers.py`).
  - Result: Pass
  - Evidence: `wc -l` measured `dataset_rows.py` (414), `dataset_row_queries.py` (295), `dataset_row_writes.py` (224), `telemetry.py` (539), `telemetry_metrics.py` (221), `agents.py` (429), `agent_graph.py` (370), `backup.py` (384), `backup_archive.py` (172), and `backup_schedule.py` (173) — all strictly `< 600` (`3,221` total). `tests/test_layers.py` exited 0.
- Criterion: All re-exports, lazy `opentelemetry` imports, monkeypatch targets (`agents.call_agent`, `agents.call_tool`), and CLI contracts remain compatible.
  - Result: Pass
  - Evidence: All telemetry, agent runtime, dataset, and CLI pytest suites passed without caller edits.
- Criterion: `.factory-state/hygiene.yaml` removes all 4 paths from `max_file_lines_skip_paths`.
  - Result: Pass
  - Evidence: Removed all 4 paths from `.factory-state/hygiene.yaml`; `factory validate --only hygiene` exited 0.
- Criterion: All targeted backend, CLI, hygiene, and ID checks pass.
  - Result: Pass
  - Evidence: See Commands Performed below.

## Checks Performed

- `wc -l backend/app/repositories/dataset_rows.py backend/app/repositories/dataset_row_queries.py backend/app/repositories/dataset_row_writes.py backend/app/services/telemetry.py backend/app/services/telemetry_metrics.py backend/app/engine/agents.py backend/app/engine/agent_graph.py sdk/python/src/superstep/cli/backup.py sdk/python/src/superstep/cli/backup_archive.py sdk/python/src/superstep/cli/backup_schedule.py` -> `414`, `295`, `224`, `539`, `221`, `429`, `370`, `384`, `172`, `173` (`3,221` total, exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_observability_stack.py tests/test_telemetry.py tests/test_metrics.py tests/test_layers.py` -> **33 passed** (`7/7` in `test_observability_stack.py`, 6.24s, exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py tests/test_telemetry.py tests/test_spans.py tests/test_metrics.py tests/test_activity_metrics.py tests/test_model_latency.py tests/test_langsmith.py tests/test_log_correlation.py tests/test_run_usage.py tests/test_ai_review_usage.py` -> **104 passed** (26.80s, exit 0)
- `cd sdk/python && .venv/bin/pytest tests/test_backup.py tests/test_cli_attachments.py tests/test_deploy.py tests/test_upgrade.py tests/test_cli.py` -> **62 passed** (7.10s, exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_agent*.py tests/test_parallel_waits.py tests/test_managed_tools.py tests/test_layers.py tests/test_api_envelope.py` (unsandboxed for local HTTP test servers in `test_agent_approval.py`, `test_agent_node.py`, `test_parallel_waits.py`) -> **87 passed** (29.18s, exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_dataset_rows.py tests/test_dataset_receipts.py tests/test_dataset_shares.py tests/test_dataset_summaries.py tests/test_dataset_write_only.py tests/test_dataset_writes_acceptance.py tests/test_dataset_relation_runtime.py tests/test_dataset_runtime.py tests/test_dataset_formula_persistence.py tests/test_dataset_schema_changes.py tests/test_dataset_scalar_types.py tests/test_dataset_csv.py` -> **81 passed, 81 skipped** (43.90s, exit 0; Postgres parametrized variants skipped locally without Postgres)
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit 0

## Defects

- Initial run missing `from .llm import call_agent` in `backend/app/engine/agents.py` caused `AttributeError` when tests monkeypatched `agents.call_agent`; fixed immediately and verified with full agent/dataset re-runs.
- Initial PR #452 CI failed 4 assertions in `tests/test_observability_stack.py` because `emitted()` only read `telemetry.__file__`; updated `emitted()` to scan both `telemetry` and `telemetry_metrics` and verified `test_observability_stack.py` (7/7) passes locally.

## Gaps Or Untested Areas

- Parametrized Postgres dataset tests (81 skipped locally) and full CI matrix + Playwright E2E will run on the Draft PR against `develop`.

## Residual Risk

- Low risk; structural split preserves every existing public/private re-export and method contract.

## Assumptions

- Target integration branch is `develop`.
