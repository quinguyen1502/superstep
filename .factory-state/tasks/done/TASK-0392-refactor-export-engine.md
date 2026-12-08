# Task

## Metadata

- Project: superstep
- Task ID: TASK-0392
- Title: Decompose remaining export engine modules under the 600-line budget
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-08
- Updated: 2026-12-08
- Priority: P2
- Size: L
- Architecture IDs: DEC-0104, DEC-0009

## Objective

Decompose the final seven grandfathered source modules in `backend/app/engine/` (`export_runtime.py`, `browser_export.py`, `browser_export_ts.py`, `dataset_python_standalone.py`, `dataset_typescript_standalone.py`, `python_export.py`, `typescript_export.py`) into cohesive sibling modules strictly under the 600-line limit with zero behavior or output changes, and clear all remaining production source paths from `.factory-state/hygiene.yaml` `max_file_lines_skip_paths`.

## Acceptance Criteria

- All 7 refactored modules and all extracted sibling modules stay strictly under 600 lines with zero layering violations (`tests/test_layers.py`).
- Byte-for-byte SHA-256 digests of `PY_APPROVAL`, `PY_MANAGED`, `TS_APPROVAL`, `TS_MANAGED`, `PY_RUNTIME`, `TS_RUNTIME`, `python_standalone()`, `typescript_standalone()`, and exported `to_python` / `to_typescript` outputs match the pre-refactor baseline exactly.
- All existing module re-exports used by callers and tests (`python_export` `AGENT`/`DECIDE`/`MODEL`/`ROUTING`/`TEMPLATES`/`lit`/`to_python`, `typescript_export.split_imports`/`to_typescript`, `browser_export` helpers, `export_runtime` constants) remain 100% compatible.
- `.factory-state/hygiene.yaml` removes all 7 export engine source paths and the grandfathered source comment from `max_file_lines_skip_paths`.
- Export, browser, dataset standalone, layer, API envelope, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` checks all pass.

## Validation Plan

- `wc -l backend/app/engine/*export*.py backend/app/engine/dataset_*_standalone*.py`
- Baseline vs refactored SHA-256 comparison script for runtime constants, standalone generators, and `to_python` / `to_typescript` outputs
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py tests/test_python_export.py tests/test_typescript_export.py tests/test_project_export.py tests/test_handoff_exports.py tests/test_code_languages.py tests/test_attachment_models.py tests/test_auto_approval_policy.py tests/test_model_fallback.py`
- `cd backend && .venv/bin/python -m pytest tests/test_export_email_adapter.py tests/test_export_fallback_files.py tests/test_export_http_pinning.py tests/test_export_http_safeguards.py tests/test_export_mcp_adapter.py tests/test_export_model_fallback.py tests/test_export_remaining.py tests/test_export_retriever_adapter.py tests/test_export_service_stubs.py`
- `cd backend && .venv/bin/python -m pytest tests/test_browser_python_export.py tests/test_browser_typescript_export.py`
- `cd backend && .venv/bin/python -m pytest tests/test_dataset_export_snapshot.py tests/test_dataset_formula_export.py tests/test_dataset_project_export.py tests/test_dataset_python_standalone.py tests/test_dataset_relation_export.py tests/test_dataset_typescript_standalone.py tests/test_dataset_acceptance.py tests/test_dataset_formula_relation_acceptance.py`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Hygiene configuration: `.factory-state/hygiene.yaml`
- Sync & hygiene decision: `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- Backend architecture: `docs/backend-architecture.md` (`DEC-0009`)
- Architecture standard: `.factory-state/standards/architecture.md`
- Review: `.factory-state/artifacts/REV-0381-TASK-0392-refactor-export-engine.md`
- QA: `.factory-state/artifacts/QA-0381-TASK-0392-refactor-export-engine.md`

## Activity Log

- 2026-12-08: Owner requested proceeding with Step 3 (decompose the 7 grandfathered export engine modules under 600 lines) before branch cleanup and release prep.
- 2026-12-08: Allocated `TASK-0392`, `REV-0381`, `QA-0381`, created branch `factory/task-0392-refactor-export-engine` from `develop`, and prepared task definition in `todo/`.
- 2026-12-08: Passed `factory ready`, moved `TASK-0392` to `doing/`, decomposed all 7 export engine modules into 27 files (`10..550` lines), removed all 7 exemptions from `.factory-state/hygiene.yaml`, verified 45/45 SHA-256 baseline digests and export/browser/dataset/layer pytest suites, wrote `REV-0381` and `QA-0381`, and moved `TASK-0392` to `review/`.
- 2026-12-08: Owner approved PR #453; moved `TASK-0392` to `done` for merge into `develop`.
