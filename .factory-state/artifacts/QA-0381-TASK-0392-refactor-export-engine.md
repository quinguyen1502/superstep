# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0381
- Task ID: TASK-0392
- QA Owner: Codex QA Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: passed to done

## Validation Scope

Line-count budget, byte-for-byte export parity, layer-boundary, API envelope, Python/TypeScript export, adapter/safeguard, browser export, dataset standalone/export, and Factory hygiene/ID verification for decomposing the remaining seven grandfathered export engine modules.

## Acceptance Criteria Coverage

- Criterion: All 7 refactored modules and extracted sibling modules remain strictly under 600 lines with valid layer boundaries (`tests/test_layers.py`).
  - Result: Pass
  - Evidence: `wc -l` measured all 27 files between `10` and `550` lines (`9,106` total; max `550` in `export_runtime_approval.py`), strictly `< 600`. `tests/test_layers.py` exited 0.
- Criterion: Byte-for-byte SHA-256 digests match the pre-refactor baseline across runtime constants, standalone builders, and generated workflows.
  - Result: Pass
  - Evidence: Baseline vs refactored verification script confirmed `Verified 45 digests; mismatches=0` across `PY_APPROVAL`, `PY_MANAGED`, `TS_APPROVAL`, `TS_MANAGED`, `PY_RUNTIME`, `TS_RUNTIME`, `python_standalone()`, `typescript_standalone()`, `python_export` constants, and `to_python` / `to_typescript` outputs on all 15 built-in templates and `EXAMPLE`.
- Criterion: `.factory-state/hygiene.yaml` removes all 7 export source exemptions and the grandfathered source comment.
  - Result: Pass
  - Evidence: Removed all 7 paths and comment from `.factory-state/hygiene.yaml`; `factory validate --only hygiene` exited 0.
- Criterion: Export, browser, dataset standalone, layer, API envelope, hygiene, and ID checks pass.
  - Result: Pass
  - Evidence: See Checks Performed below.

## Checks Performed

- `wc -l backend/app/engine/export_runtime*.py backend/app/engine/browser_export*.py backend/app/engine/dataset_*standalone*.py backend/app/engine/python_export*.py backend/app/engine/typescript_export*.py` -> 27 files, range `10..550` lines (`9,106` total, exit 0)
- Baseline SHA-256 parity script (45 digests) -> `Verified 45 digests; mismatches=0` (exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py tests/test_python_export.py tests/test_typescript_export.py tests/test_project_export.py tests/test_handoff_exports.py tests/test_code_languages.py tests/test_attachment_models.py tests/test_auto_approval_policy.py tests/test_model_fallback.py` -> **122 passed, 30 skipped** (86.12s, exit 0; Deno checks skipped locally without `deno`)
- `cd backend && .venv/bin/python -m pytest tests/test_export_email_adapter.py tests/test_export_fallback_files.py tests/test_export_http_pinning.py tests/test_export_http_safeguards.py tests/test_export_mcp_adapter.py tests/test_export_model_fallback.py tests/test_export_remaining.py tests/test_export_retriever_adapter.py tests/test_export_service_stubs.py` (unsandboxed with `/usr/local/bin` on PATH) -> **47 passed, 41 skipped** (61.18s, exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_browser_python_export.py tests/test_browser_typescript_export.py` (unsandboxed with `/usr/local/bin` on PATH) -> **29 passed** (51.15s, exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_dataset_export_snapshot.py tests/test_dataset_formula_export.py tests/test_dataset_project_export.py tests/test_dataset_python_standalone.py tests/test_dataset_relation_export.py tests/test_dataset_typescript_standalone.py tests/test_dataset_acceptance.py tests/test_dataset_formula_relation_acceptance.py` (unsandboxed with `/usr/local/bin` on PATH) -> **15 passed, 40 skipped** (60.30s, exit 0)
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit 0

## Defects

- Initial run of `python_export.py` failed with `NameError: name 'keyword' is not defined` because `import keyword` was omitted during extraction; fixed immediately and re-verified 45/45 SHA-256 digests plus full export pytest suites.

## Gaps Or Untested Areas

- Deno TypeScript export checks (`deno check` / `deno run`) and PostgreSQL dataset standalone tests skipped locally (`30` / `41` / `40` skips) without local `deno` and Postgres; both are covered by GitHub Actions CI on the Ready PR.

## Residual Risk

- Low risk; byte-for-byte export generation parity holds across all runtimes, templates, and standalone generators.

## Assumptions

- Target integration branch is `develop`.
