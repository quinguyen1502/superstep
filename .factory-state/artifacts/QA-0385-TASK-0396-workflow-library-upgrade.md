# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0385
- Task ID: TASK-0396
- QA Owner: QA Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: passed to done

## Validation Scope

Verification of the Workflow Library upgrade (`TASK-0396`):
- `T.sanitize()` handling of `storage_file` (`collection_id`, `file_id`) and `environment_version_id`
- `T.requirements_of()` and `/api/templates` `category` + `requires` metadata
- 5 new built-in templates (`builtin-ticket-intake`, `builtin-dataset-summary`, `builtin-storage-qa`, `builtin-code-transform`, `builtin-managed-expense-review`) and offline mock test suites (`BUILTINS` 15 -> 20)
- `TemplateGallery` search, scope/category filtering, setup requirement badges, empty filter reset, and EN/VI translations
- Export parity (`test_python_export.py`, `test_typescript_export.py`) and bilingual Handbook docs

## Acceptance Criteria Coverage

- Criterion: `T.sanitize()` blanks `storage_file.collection_id` / `file_id` (keeping `source` / `field`) and pops `environment_version_id`.
  - Result: Pass
  - Evidence: `tests/test_templates.py::test_sanitize_strips_refs_secrets_and_runtime` verified both static `source="file"` and dynamic `source="input"` `storage_file` bindings plus `environment_version_id` removal without mutating source objects.
- Criterion: All 20 built-in templates are structurally valid, localized in EN/VI, and pass offline mock test runs.
  - Result: Pass
  - Evidence: `tests/test_templates.py` verified `T.problems(...) == []`, allowed setup-placeholder issues only, EN/VI locale completeness, channel deadline rules (`8` channel Human nodes), `CODE_WRITE_FORBIDDEN` enforcement for normal editors on `builtin-code-transform`, and `test_builtin_test_cases_pass_in_mock_mode` passing all test cases for all 20 built-in templates after binding KB/Dataset (`read_write` for writes, `read` for aggregates)/Storage/Credential/Managed MCP resources.
- Criterion: `/api/templates` exposes `category` and `requires` and `TemplateGallery` filters, badges, and mobile/desktop layouts work cleanly without violating UI conventions or alignment guardrails.
  - Result: Pass
  - Evidence: `test_requirements_and_categories` passed; Vitest `src/lib/__tests__/templates.test.ts` and `locales.test.ts` passed inside `npm test`; `npm run lint` and `npm run build` exited 0; Playwright `e2e/templates.spec.ts` + `e2e/alignment.spec.ts` (`11 passed`) verified all 20 cards, `tpl-cat-data` filtering, search (`#tpl-search`), setup badges (`tpl-req-*`), `#tpl-filter-empty` / `#tpl-filter-clear`, zero `[data-channel-logo]` on cards, and zero overflow at `390x844`; light/dark desktop and mobile screenshots visually verified.
- Criterion: Export tests, backend layers, API envelope, Handbook strict builds, and Factory hygiene/ID checks pass.
  - Result: Pass
  - Evidence: Backend pytest (`100 passed, 31 skipped`), Handbook EN/VI `zensical build` + `check_images.py site`, color/hex greps (0 hits), `factory validate --only hygiene`, and `factory ids check --ref origin/develop` all exited 0.

## Checks Performed

- `cd backend && .venv/bin/python -m pytest -q tests/test_templates.py tests/test_python_export.py tests/test_typescript_export.py tests/test_workflow_tool_template.py tests/test_validation_messages.py tests/test_layers.py tests/test_api_envelope.py` -> **100 passed, 31 skipped** (optional Deno/Postgres/Redis tests skipped when tool/env unset; exit 0)
- `npm run lint && npm test && npm run build` -> exit 0 (`oxlint` 0 errors, `ui-class check: no hits`, 45 frontend Vitest files + `@superstep/react` + `@superstep/sdk` passed, Vite + widget build succeeded)
- UI convention colour/hex grep checks (`docs/ui-conventions.md`) -> 0 hits, exit 0
- `cd frontend && TEMPLATE_SHOTS_DIR="..." PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run e2e -- templates.spec.ts alignment.spec.ts` -> **11 passed** (exit 0)
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site` -> `No issues found`, `all images found`, exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit 0

## Defects

- `builtin-code-transform` initial equals check used a dict instead of canonical JSON text (caught by `checks.errors()`); changed to canonical JSON string `'{"count": ...}'`.
- Initial `test_builtin_test_cases_pass_in_mock_mode` granted `"write"` for `builtin-ticket-intake` which projects `["title", "priority", "status"]`, requiring `"read_write"` per `dataset_rows._write_projection`; updated test grant to `"read_write"` and clarified EN/VI Handbook notes.
- Initial Vitest fixture strings in `templates.test.ts` and search string in `templates.spec.ts` tripped `factory validate --only hygiene` Vietnamese-outside-i18n check; switched test fixtures to Latin accented strings / `vt(...)`.
- Initial handbook link `(code.md)` failed strict Zensical check; corrected to `(code-mode.md)`.

## Gaps Or Untested Areas

- Full backend test suite outside the 7 targeted files and non-template Playwright specs will execute on GitHub Actions CI when the Draft PR is pushed.
- Deno live execution tests in `test_typescript_export.py` were skipped locally (31 skipped across export tests without Deno on PATH) and will run on CI where Deno is installed.

## Residual Risk

- Low risk: existing built-in template behavior and desktop/mobile dialog semantics remain backward compatible while extending `BUILTINS` to 20 templates.

## Assumptions

- Target integration branch is `develop`; Draft PR awaits owner review before moving to `done` and merging, followed by PR 2 (`Studio Authoring MCP + OAuth 2.1`).
