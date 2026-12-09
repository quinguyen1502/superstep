# Task

## Metadata

- Project: superstep
- Task ID: TASK-0395
- Title: Add dedicated mobile dataset detail screen and enable Storage by default
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-08
- Updated: 2026-12-08
- Priority: P1
- Size: M
- Architecture IDs: DEC-0008, DEC-0009, DEC-0104

## Objective

1. **Dedicated mobile dataset detail screen (`Datasets.tsx`)**: On phone viewports (`< 768px`), split the dataset experience into a clean catalog list screen at `/datasets` (with `StudioHeader`, dataset creation, and full-width dataset links) and a dedicated full-height detail screen at `/datasets/:id` that hides `StudioHeader` and the catalog sidebar in favor of a compact detail header (`Back to datasets`, dataset title/description, `Dataset actions`) to maximize vertical space for the table grid.
2. **Enable `STUDIO_ENABLE_STORAGE=1` by default**: Default `STUDIO_ENABLE_STORAGE` to `1` across runtime config, `Dockerfile`, `docker-compose.yml`, and `.env.example` (allowing explicit opt-out via `STUDIO_ENABLE_STORAGE=0`/`false`/`no`/`off`), seed an idempotent read-only sample collection (`Operations docs`) with previewable sample files shared across demo visitors, block visitor writes (`DEMO_READ_ONLY`) and demo workflow Storage reads (`STORAGE_TRIGGER_UNAVAILABLE`), and update backend tests and EN/VI documentation.

## Acceptance Criteria

- Opening `/datasets` on mobile (`< 768px`) shows `StudioHeader`, catalog header (`title` + `+` button without desktop sidebar collapse button), full-width dataset links with mobile chevron cue, expandable/clean `viewOnly` notice if applicable, and no redundant "Select a dataset" placeholder card; empty state still shows `dataset-empty` directly below `StudioHeader`.
- Opening `/datasets/:id` on mobile (`< 768px`) hides `StudioHeader` and `<aside>` catalog, rendering a compact `56px` `<header data-testid="dataset-mobile-header">` with `#dataset-back-btn` (`/datasets`), dataset title/description, and `DatasetActionsMenu`, even while loading or on missing/error states.
- Mobile detail view maximizes table container height (`>= 420px` on 390x844), preserves no horizontal overflow, avoids double borders between `<header>` and `<TabsList>`, and keeps desktop (`>= 768px`) behavior unchanged (`StudioHeader`, collapsible sidebar, breadcrumb heading).
- `config.storage_enabled()` returns `True` by default in and out of demo mode (`STUDIO_ENABLE_STORAGE` defaults to `1`), returning `False` only when `STUDIO_ENABLE_STORAGE` is explicitly set to `0`/`false`/`no`/`off`; `Dockerfile`, `docker-compose.yml`, and `.env.example` reflect `STUDIO_ENABLE_STORAGE=1` defaults.
- `demo_storage.py` seeds team `demo-storage`, collection `demo-operations-docs` (`Operations docs`), and 4 sample files (`support-playbook.md`, `monthly-metrics.csv`, `release-checklist.txt`, `routing-rules.json`) idempotently on demo startup when `storage_enabled()` is `True`, and shares the collection read-only with existing and new demo visitors (`demo-v-*`).
- Demo visitors can list collections, inspect collection usage (`can_write: false`), search/list/preview/download sample files, cannot access admin private collections (`STORAGE_COLLECTION_NOT_FOUND`), receive `403 DEMO_READ_ONLY` on Storage writes, and workflow Storage reads in demo mode fail with `STORAGE_TRIGGER_UNAVAILABLE` (or `STORAGE_DISABLED` when `STUDIO_ENABLE_STORAGE=0`).
- `backend/tests/conftest.py` isolates `STUDIO_STORAGE_FS_PATH` to a temp directory; `backend/tests/test_demo_storage.py` passes; `backend/tests/test_storage_acceptance.py` and existing demo/storage/layer/envelope tests pass.
- EN/VI docs (`docs/deploy/demo*.md`, `docs/deploy/env-vars*.md`, `docs/storage-library.md`, `handbook/docs/{en,vi}/guide/storage.md`, `handbook/docs/{en,vi}/reference/configuration.md`) are updated and Handbook builds strictly without errors or missing images.
- `npm run lint`, `npm test`, `npm run build`, colour/hex grep checks, Playwright E2E (`mobile.spec.ts`, `alignment.spec.ts`, `datasets.spec.ts`, `dataset-studio-states.spec.ts`, `dataset-grid-usability.spec.ts`, `storage.spec.ts`), and `factory validate --only hygiene` / `factory ids check --ref origin/develop` all pass.

## Validation Plan

- `cd backend && .venv/bin/python -m pytest tests/test_demo_storage.py tests/test_demo_dataset.py tests/test_demo_mode.py tests/test_demo_visitors.py tests/test_storage_library.py tests/test_storage_workflow_read.py tests/test_storage_acceptance.py tests/test_layers.py tests/test_api_envelope.py tests/test_paas_deploy.py -q`
- `npm run lint && npm test && npm run build`
- UI convention colour/hex grep checks (`docs/ui-conventions.md`)
- `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run e2e -- mobile.spec.ts alignment.spec.ts datasets.spec.ts dataset-studio-states.spec.ts dataset-grid-usability.spec.ts storage.spec.ts`
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- UI Conventions: `docs/ui-conventions.md` (`DEC-0008`)
- Backend Architecture: `docs/backend-architecture.md` (`DEC-0009`)
- Prior Mobile Task: `.factory-state/tasks/done/TASK-0387-studio-mobile-ui-ux.md`
- Review: `.factory-state/artifacts/REV-0384-TASK-0395-mobile-dataset-detail-and-demo-storage.md`
- QA: `.factory-state/artifacts/QA-0384-TASK-0395-mobile-dataset-detail-and-demo-storage.md`

## Activity Log

- 2026-12-08: Owner requested (1) a dedicated mobile dataset detail screen that hides the app header to maximize vertical space, and (2) enabling Storage by default on the public demo.
- 2026-12-08: Allocated `TASK-0395`, `REV-0384`, `QA-0384` and created branch `factory/task-0395-mobile-dataset-detail-and-demo-storage` from `develop`.
- 2026-12-08: Implemented dedicated mobile dataset detail screen (`Datasets.tsx`), enabled demo Storage by default (`config.py`, `demo_storage.py`, `demo_service.py`), updated EN/VI documentation, updated mobile/dataset E2E tests and backend tests, completed Review (`REV-0384`) and QA (`QA-0384`), and moved task to review on Draft PR against `develop`.
- 2026-12-08: Per owner follow-up, always enabled `STUDIO_ENABLE_STORAGE=1` by default across `config.py`, `Dockerfile`, `docker-compose.yml`, `.env.example`, docs, and tests; re-verified backend tests (`51 passed, 17 skipped`), Handbook build, and hygiene checks.
- 2026-12-08: Owner approved merging PR #458 into `develop`; moved task to `done` on the same PR, rebased/squashed to one commit, and prepared for merge.
