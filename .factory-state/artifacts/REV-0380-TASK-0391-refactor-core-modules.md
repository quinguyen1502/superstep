# Review

## Metadata

- Project: superstep
- Review ID: REV-0380
- Task ID: TASK-0391
- Reviewer: Codex Review Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: approved for QA

## Review Scope

- Decomposed `backend/app/repositories/dataset_rows.py` (825 -> 414 lines):
  - `backend/app/repositories/dataset_row_queries.py` (295 lines): query/filter dataclasses (`WorkflowWrite`, `ConnectedWrite`, `RelationAccess`, `RowFilter`, `RowFilterGroup`, `FOLD_COLLATIONS`) and query/projection/summary builders.
  - `backend/app/repositories/dataset_row_writes.py` (224 lines): key lookups, auto-numbering, relation target checks, batch updates, and CSV/batch row imports.
- Decomposed `backend/app/services/telemetry.py` (630 -> 539 lines):
  - `backend/app/services/telemetry_metrics.py` (221 lines): OpenTelemetry metric constants, snapshot state, summaries, lazy instrument builders, and gauge registration.
- Decomposed `backend/app/engine/agents.py` (725 -> 429 lines):
  - `backend/app/engine/agent_graph.py` (370 lines): schema validation, slot/ID helpers, parameter/handoff specs, graph expansion, snapshot, step budget, and router helpers.
- Decomposed `sdk/python/src/superstep/cli/backup.py` (713 -> 384 lines):
  - `sdk/python/src/superstep/cli/backup_archive.py` (172 lines): backup format/manifest/tarball helpers, attachment spill handling, and private file helpers.
  - `sdk/python/src/superstep/cli/backup_schedule.py` (173 lines): launchd/systemd/cron unit generators and schedule installation helpers.
- Updated `.factory-state/hygiene.yaml` to remove `backend/app/engine/agents.py`, `backend/app/services/telemetry.py`, `backend/app/repositories/dataset_rows.py`, and `sdk/python/src/superstep/cli/backup.py` from `max_file_lines_skip_paths`.
- Updated `backend/tests/test_observability_stack.py` (`emitted()`) so the static metric scanner reads both `app.services.telemetry` and `app.services.telemetry_metrics`.

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0391-refactor-core-modules.md`
- `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- `.factory-state/standards/architecture.md`
- `.factory-state/standards/coding.md`
- `docs/backend-architecture.md` (`DEC-0009`)

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- `backend/app/services/telemetry.py` stands at 539 lines, strictly within the 600-line `hygiene.yaml` ceiling though above the 450-line soft target; span/log/trace helpers remain cleanly grouped inside a single cohesive runtime file without needing another split unless telemetry grows further.
- Remaining entries in `.factory-state/hygiene.yaml` `max_file_lines_skip_paths` are generated schema/export files (`models_export.py`, `schemas.py`), Alembic migrations, frontend bundled types, and test modules.

## Standards And Architecture Alignment

- **Module cohesion and size**: All 10 refactored and extracted files range from 172 to 539 lines (`3,221` lines total), well under the 600-line ceiling enforced by `.factory-state/hygiene.yaml`.
- **Layer boundaries & compatibility**: `tests/test_layers.py` and `tests/test_api_envelope.py` pass cleanly. Existing re-exports (`call_agent`, `call_tool`, `WorkflowWrite`, `ConnectedWrite`, `RelationAccess`, `RowFilter`, `RowFilterGroup`, `BackupError`, telemetry constants/lazy `opentelemetry` imports) preserve all runtime callers and test monkeypatch targets.

## Validation Review

- Verified telemetry pytest batch (`104 passed`), observability stack + telemetry + metrics + layers (`33 passed`, including `test_observability_stack.py` 7/7), Python CLI pytest batch (`62 passed`), agent/layers/API-envelope pytest batch (`87 passed`, unsandboxed for local loopback HTTP test servers), dataset pytest batch (`81 passed, 81 skipped` on local SQLite without Postgres), `wc -l`, `factory validate --only hygiene`, and `factory ids check --ref origin/develop`.

## Assumptions

- Target integration branch is `develop`.

## Required Follow-Up

- Proceed to QA sign-off and await owner merge approval on the Draft PR.

## Review Decision

Approved for QA.
