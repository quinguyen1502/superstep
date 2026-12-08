# Task

## Metadata

- Project: superstep
- Task ID: TASK-0396
- Title: Upgrade workflow template library with sanitize fixes, filters, setup badges, and 5 new built-in templates
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-08
- Updated: 2026-12-08
- Priority: P1
- Size: M
- Requirement IDs: REQ-0015
- Architecture IDs: DEC-0008, DEC-0009, DEC-0028

## Objective

Upgrade the workflow template library (Direction B, PR 1 of 2):
1. Fix `backend/app/engine/templates.py` `sanitize()` so `storage_file` (`collection_id`, `file_id`) and `environment_version_id` are stripped when saving or exporting templates, and add deterministic `requirements_of()` and categories for templates.
2. Add 5 new built-in workflow templates (`builtin-ticket-intake`, `builtin-dataset-summary`, `builtin-storage-qa`, `builtin-code-transform`, `builtin-managed-expense-review`) covering Datasets, Storage library, Code nodes, and Managed MCP + AI review, bringing the built-in catalog from 15 to 20 templates with offline-runnable mock test cases and full EN/VI translations.
3. Upgrade `TemplateGallery` (`frontend/src/components/template-gallery.tsx` & `frontend/src/lib/templates.ts`) with search, scope filter, category filter, and setup requirement badges using strict shadcn/ui theme tokens without breaking mobile (`390x844`) or alignment guardrails.
4. Update backend unit/export parity tests, frontend unit/E2E tests, and EN/VI handbook documentation.

## Acceptance Criteria

- `T.sanitize(wf)` clears `storage_file.collection_id` and `storage_file.file_id` (preserving `source` and `field` when `source == "input"`) and removes `environment_version_id` completely (`not in d` rather than `""`) so saved/exported workflows using Storage or Code environments remain portable and valid.
- `T.BUILTINS` contains 20 built-in templates (15 existing + 5 new: `builtin-ticket-intake`, `builtin-dataset-summary`, `builtin-storage-qa`, `builtin-code-transform`, `builtin-managed-expense-review`), split across `template_builtins.py` and `templates.py` while keeping every file under 600 lines.
- All 20 built-in templates pass `T.problems(...) == []`, have valid mock test cases (`1 <= len <= 3`), pass offline mock test runs (`test_builtin_test_cases_pass_in_mock_mode`, after binding test resources where required), and have matching EN/VI names and descriptions.
- `/api/templates` includes `category` (for built-ins: `starter`, `approvals`, `agents`, `data`, `integrations`; `None` for custom) and `requires` (`requirements_of(graph)`) while keeping existing fields intact.
- `TemplateGallery` provides search (`#tpl-search`), scope pills (`tpl-scope-*`), category pills (`tpl-cat-*`), filter reset (`#tpl-filter-clear`), setup requirement badges (`tpl-req-*`) without channel logos (`[data-channel-logo]` count 0), clean mobile wrapping (`390x844`), and Vitest + Playwright E2E coverage.
- Export parity (`test_python_export.py`, `test_typescript_export.py`), `test_layers.py`, `test_api_envelope.py`, `npm run lint`, `npm test`, `npm run build`, `alignment.spec.ts`, `templates.spec.ts`, EN/VI handbook build (`zensical build` + `check_images.py`), and `factory validate --only hygiene` / `factory ids check --ref origin/develop` all pass.

## Validation Plan

- `cd backend && .venv/bin/python -m pytest -q tests/test_templates.py tests/test_python_export.py tests/test_typescript_export.py tests/test_workflow_tool_template.py tests/test_validation_messages.py tests/test_layers.py tests/test_api_envelope.py`
- `npm run lint && npm test && npm run build`
- UI convention colour/hex grep checks (`docs/ui-conventions.md`)
- `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run e2e -- templates.spec.ts alignment.spec.ts`
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Requirement: `.factory-state/artifacts/REQ-0015-template-library.md`
- Decision: `.factory-state/decisions/DEC-0028-template-library.md`
- UI Conventions: `docs/ui-conventions.md` (`DEC-0008`)
- Backend Architecture: `docs/backend-architecture.md` (`DEC-0009`)
- Review: `.factory-state/artifacts/REV-0385-TASK-0396-workflow-library-upgrade.md`
- QA: `.factory-state/artifacts/QA-0385-TASK-0396-workflow-library-upgrade.md`

## Activity Log

- 2026-12-08: Owner chose to implement both Direction B (PR 1: Workflow Library Upgrade) and Direction A (PR 2: Studio Authoring MCP + OAuth 2.1) as two sequential PRs on `develop`.
- 2026-12-08: Allocated `TASK-0396`, `REV-0385`, `QA-0385`.
- 2026-12-08: Implemented sanitize fixes for `storage_file` and `environment_version_id`, added 5 built-in templates (`BUILTINS` 15 -> 20) with mock test cases and EN/VI locales, added `category` and `requires` metadata, upgraded `TemplateGallery` with search/scope/category filters and requirement badges, updated EN/VI handbook docs, passed backend/frontend/Playwright/handbook/hygiene checks, completed `REV-0385` and `QA-0385`, and moved task to `qa` on Draft PR against `develop`.
- 2026-12-08: Owner approved merging PR #459 into develop; moved task to done on the same PR, squashed to one commit, and prepared for merge.
