# Review

## Metadata

- Project: superstep
- Review ID: REV-0385
- Task ID: TASK-0396
- Reviewer: Review Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: approved for QA

## Review Scope

- Sanitize fix, template requirement discovery, and 5 new built-in templates (`BUILTINS` 15 -> 20): `backend/app/engine/template_builtins.py`, `backend/app/engine/templates.py`, `backend/app/services/template_service.py`
- Backend tests & export parity updates: `backend/tests/test_templates.py`, `backend/tests/test_python_export.py`, `backend/tests/test_typescript_export.py`
- Frontend Template Gallery search, scope/category filters, requirement badges & EN/VI locales: `frontend/src/lib/templates.ts`, `frontend/src/lib/__tests__/templates.test.ts`, `frontend/src/components/template-gallery.tsx`, `frontend/src/locales/en.json`, `frontend/src/locales/vi.json`
- Playwright E2E & bilingual handbook documentation: `frontend/e2e/templates.spec.ts`, `handbook/docs/en/guide/templates.md`, `handbook/docs/vi/guide/templates.md`

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0396-workflow-library-upgrade.md`
- `.factory-state/artifacts/REQ-0015-template-library.md`
- `.factory-state/decisions/DEC-0028-template-library.md`
- `docs/ui-conventions.md` (`DEC-0008`)
- `docs/backend-architecture.md` (`DEC-0009`)

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- `test_python_export.py` and `test_typescript_export.py` exclude Dataset and Storage built-in templates from standalone offline `same_run` comparison (since runtime Dataset/Storage backends are not mocked by standalone export harness stubs) and populate AI-review judge credential stubs in `picked()`; `test_all_builtin_templates_export_valid_python()` still verifies Python code generation, AST parsing, and unused-import hygiene across all 20 built-in templates.

## Standards And Architecture Alignment

- **Module cohesion and size**: Built-in template expansion lives cleanly in `backend/app/engine/template_builtins.py` (384 lines), keeping `templates.py` (446 lines), `template_service.py` (99 lines), `template-gallery.tsx` (177 lines), and all modified files well under the 600-line hygiene ceiling.
- **Sanitization & validation safety**: `T.sanitize()` pops `environment_version_id` completely (`None` / absent instead of `""`, matching `validator.py` line 129's `is None` default-runtime check) and clears `storage_file.collection_id` and `storage_file.file_id` while keeping `source` and `field` for dynamic input bindings.
- **Layer & API envelope compliance (`DEC-0009`)**: `templates.py` and `template_builtins.py` remain pure engine modules; `TemplateService._summary()` enriches responses with `category` and `requires` without breaking existing fields (`tests/test_layers.py`, `tests/test_api_envelope.py` pass).
- **UI Conventions Checklist (`docs/ui-conventions.md`)**:
  - [x] Uses shadcn `Input`, `Button`, `Badge` (`size="sm"`), `Alert`, `Dialog`, `Skeleton`, and `useConfirmDelete`.
  - [x] Color and hex grep checks (`frontend/src --exclude-dir=ui`, `*.tsx` excluding `ui/` & `channel-logo.tsx`) returned zero hits.
  - [x] Zero `[data-channel-logo]` elements on template cards (requirement badges are plain `Badge` pills).
  - [x] Identical keys in `en.json` and `vi.json`; `locales.test.ts` Vietnamese glossary & parity checks pass.
  - [x] Single size variant per control row (`Input` + default `Button` `#tpl-import`; `size="sm"` filter pills and card actions); `npm run lint` (`oxlint` + `check-ui-classes.mjs --strict`) and `e2e/alignment.spec.ts` pass.
  - [x] Visual inspection confirmed desktop (`1280x800`) and mobile (`390x844`) layout in light and dark themes with zero horizontal overflow.

## Validation Review

- Verified targeted backend pytest suite (`100 passed, 31 skipped`), `npm run lint && npm test && npm run build`, UI color/hex greps, Playwright E2E (`alignment.spec.ts` + `templates.spec.ts`: `11 passed`), handbook EN/VI strict builds + `check_images.py`, `factory validate --only hygiene`, and `factory ids check --ref origin/develop`.

## Review Decision

Approved for QA.
