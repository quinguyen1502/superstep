# Task

## Metadata

- Project: superstep
- Task ID: TASK-0391
- Title: Decompose dataset_rows, telemetry, agents, and cli backup under the 600-line budget
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-03
- Updated: 2026-12-08
- Priority: P2
- Size: L
- Architecture IDs: DEC-0104, DEC-0009

## Objective

Decompose the four remaining non-export grandfathered modules (`backend/app/repositories/dataset_rows.py`, `backend/app/services/telemetry.py`, `backend/app/engine/agents.py`, `sdk/python/src/superstep/cli/backup.py`) into cohesive modules strictly under the 600-line limit with zero behavior or caller changes, and remove all four paths from `.factory-state/hygiene.yaml` `max_file_lines_skip_paths`.

## Acceptance Criteria

- All 4 refactored modules and their 6 new cohesive sibling modules (`dataset_row_queries.py`, `dataset_row_writes.py`, `telemetry_metrics.py`, `agent_graph.py`, `backup_archive.py`, `backup_schedule.py`) stay strictly under 600 lines (targeting <=450 lines per file) with zero layering violations (`tests/test_layers.py`).
- All public/private re-exports, lazy `opentelemetry` imports (`test_metrics.py`), `agents.call_tool` monkeypatch targets (`test_agent_handoff_engine.py`, `test_parallel_waits.py`), and CLI helper contracts remain 100% compatible.
- `.factory-state/hygiene.yaml` removes `backend/app/repositories/dataset_rows.py`, `backend/app/services/telemetry.py`, `backend/app/engine/agents.py`, and `sdk/python/src/superstep/cli/backup.py` from `max_file_lines_skip_paths`.
- Backend layer/envelope/telemetry/agent/dataset pytest suites, Python CLI pytest suites, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` all pass.

## Validation Plan

- `wc -l backend/app/repositories/dataset_rows.py backend/app/repositories/dataset_row_queries.py backend/app/repositories/dataset_row_writes.py backend/app/services/telemetry.py backend/app/services/telemetry_metrics.py backend/app/engine/agents.py backend/app/engine/agent_graph.py sdk/python/src/superstep/cli/backup.py sdk/python/src/superstep/cli/backup_archive.py sdk/python/src/superstep/cli/backup_schedule.py`
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py tests/test_telemetry.py tests/test_spans.py tests/test_metrics.py tests/test_activity_metrics.py tests/test_model_latency.py tests/test_langsmith.py tests/test_log_correlation.py tests/test_run_usage.py tests/test_ai_review_usage.py`
- `cd backend && .venv/bin/python -m pytest tests/test_agent*.py tests/test_parallel_waits.py tests/test_managed_tools.py`
- `cd backend && .venv/bin/python -m pytest tests/test_dataset_rows.py tests/test_dataset_receipts.py tests/test_dataset_shares.py tests/test_dataset_summaries.py tests/test_dataset_write_only.py tests/test_dataset_writes_acceptance.py tests/test_dataset_relation_runtime.py tests/test_dataset_runtime.py tests/test_dataset_formula_persistence.py tests/test_dataset_schema_changes.py tests/test_dataset_scalar_types.py tests/test_dataset_csv.py`
- `cd sdk/python && .venv/bin/pytest tests/test_backup.py tests/test_cli_attachments.py tests/test_deploy.py tests/test_upgrade.py tests/test_cli.py`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Hygiene configuration: `.factory-state/hygiene.yaml`
- Sync & hygiene decision: `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- Backend architecture: `docs/backend-architecture.md` (`DEC-0009`)
- Architecture standard: `.factory-state/standards/architecture.md`
- Review: `.factory-state/artifacts/REV-0380-TASK-0391-refactor-core-modules.md`
- QA: `.factory-state/artifacts/QA-0380-TASK-0391-refactor-core-modules.md`

## Activity Log

- 2026-12-03: Owner approved proceeding with PR 4c (`dataset_rows.py`, `telemetry.py`, `agents.py`, `backup.py`).
- 2026-12-03: Allocated `TASK-0391`, `REV-0380`, `QA-0380`, created branch `factory/task-0391-refactor-core-modules` from `develop`, and prepared task definition in `todo/`.
- 2026-12-08: Passed `factory ready` and moved `TASK-0391` to `doing/` to decompose `dataset_rows.py`, `telemetry.py`, `agents.py`, and `backup.py`.
- 2026-12-08: Decomposed all 4 modules under the 600-line budget (`dataset_rows.py` 414, `telemetry.py` 539, `agents.py` 429, `backup.py` 384), verified backend/CLI pytest and hygiene checks, wrote `REV-0380` and `QA-0380`, and moved `TASK-0391` to `review/`.
- 2026-12-08: Owner approved PR #452; moved `TASK-0391` to `done` for merge into `develop`.
