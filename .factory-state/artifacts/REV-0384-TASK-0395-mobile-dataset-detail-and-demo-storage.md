# Review

## Metadata

- Project: superstep
- Review ID: REV-0384
- Task ID: TASK-0395
- Reviewer: Review Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: approved for QA

## Review Scope

- Dedicated mobile dataset detail screen and list/detail split: `frontend/src/pages/Datasets.tsx`
- Always-on default `STUDIO_ENABLE_STORAGE=1` enablement & idempotent demo sample collection seeding: `backend/app/core/config.py`, `Dockerfile`, `docker-compose.yml`, `.env.example`, `backend/app/services/demo_storage.py`, `backend/app/services/demo_service.py`
- Backend test isolation & coverage: `backend/tests/conftest.py`, `backend/tests/test_demo_storage.py`, `backend/tests/test_storage_acceptance.py`
- E2E coverage: `frontend/e2e/mobile.spec.ts`, `frontend/e2e/datasets.spec.ts`
- Bilingual EN/VI documentation: `docs/deploy/demo.md`, `docs/deploy/demo.vi.md`, `docs/deploy/env-vars.md`, `docs/deploy/env-vars.vi.md`, `docs/storage-library.md`, `handbook/docs/en/guide/storage.md`, `handbook/docs/vi/guide/storage.md`, `handbook/docs/en/reference/configuration.md`, `handbook/docs/vi/reference/configuration.md`

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0395-mobile-dataset-detail-and-demo-storage.md`
- `docs/ui-conventions.md` (`DEC-0008`)
- `docs/backend-architecture.md` (`DEC-0009`)
- `.factory-state/tasks/done/TASK-0387-studio-mobile-ui-ux.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- Two desktop Playwright tests in `frontend/e2e/datasets.spec.ts` previously resized to `390x844` while already on `/datasets/:id` and expected mobile sidebar collapse controls and `#theme-btn` in `StudioHeader`. Both were updated to toggle dark mode on desktop prior to resizing and assert `[data-testid="dataset-mobile-header"]` on mobile, preserving desktop and mobile pinning/filter coverage.

## Standards And Architecture Alignment

- **Module cohesion and size**: `frontend/src/pages/Datasets.tsx` stays at 419 lines and `backend/app/services/demo_storage.py` is 117 lines, both well under the 600-line ceiling.
- **Shared-primitive reuse**: `Datasets.tsx` reuses `useIsMobile`, `StudioHeader`, `DatasetActionsMenu`, shadcn `Button`, `Alert`, `Empty`, `Tabs`, and existing EN/VI i18n keys (`dataset.backToDatasets`, `dataset.title`, `dataset.datasetActions`); shared variables `viewOnlyNotice` and `datasetActionsMenu` prevent duplicate DOM subtrees. `demo_storage.py` mirrors `demo_dataset.py` and delegates uploads through `StorageService.upload()`.
- **Backend architecture & security boundaries (`DEC-0009`)**: `config.storage_enabled()` defaults to `True` (`STUDIO_ENABLE_STORAGE=1`) unless explicitly disabled (`0`/`false`/`no`/`off`). In `demo_mode()`, visitors keep `viewer` permissions (`can_create: false`, `can_write: false`), write methods are rejected with `403 DEMO_READ_ONLY` by `install_demo_guard`, admin private collections remain hidden (`404 STORAGE_COLLECTION_NOT_FOUND`), and demo workflow runtime Storage reads continue failing with `STORAGE_TRIGGER_UNAVAILABLE` (tested in `tests/test_layers.py`, `tests/test_demo_storage.py`, `tests/test_storage_acceptance.py`, and `tests/test_paas_deploy.py`).
- **UI Conventions Checklist (`docs/ui-conventions.md`)**:
  - [x] No custom widget where shadcn has a component.
  - [x] Color token grep check (`frontend/src --exclude-dir=ui`) returned zero hits.
  - [x] Hex color grep check (`*.tsx`, excluding `ui/` and `channel-logo.tsx`) returned zero hits.
  - [x] No delete/remove/revoke/unlink flows altered.
  - [x] No node template fields added.
  - [x] No semantic warning/alert icon colors downgraded.
  - [x] Existing EN/VI i18n keys reused; `npm test` (`locales.test.ts`) passed.
  - [x] Mobile header uses `h-14` (`56px`) with standard `size="icon"` buttons; `npm run lint` (`oxlint` + `check-ui-classes.mjs --strict`) reported `ui-class check: no hits` and 0 errors.
  - [x] Node Config tabs unchanged.
  - [x] Screenshots captured and inspected in both light and dark modes at `390x844` (`list`, `editor`, `viewer`).

## Validation Review

- Verified targeted backend suite (`51 passed, 17 skipped`), `npm run lint && npm test && npm run build`, UI color/hex greps, Playwright E2E specs (`mobile.spec.ts`, `datasets.spec.ts`, `alignment.spec.ts`, `dataset-studio-states.spec.ts`, `dataset-grid-usability.spec.ts`, `dataset-formula.spec.ts`, `dataset-relation.spec.ts`, `dataset-live.spec.ts`, `storage.spec.ts`), handbook EN/VI strict builds + `check_images.py`, and Factory hygiene/ID checks.

## Review Decision

Approved for QA.
