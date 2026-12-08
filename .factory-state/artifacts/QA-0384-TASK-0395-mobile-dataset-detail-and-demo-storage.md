# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0384
- Task ID: TASK-0395
- QA Owner: QA Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: passed to done

## Validation Scope

Verification of dedicated mobile dataset detail layout and default demo Storage enablement:
- Mobile list/detail split on `/datasets` and `/datasets/:id` (`frontend/src/pages/Datasets.tsx`)
- Always-on default `STUDIO_ENABLE_STORAGE=1` across backend configuration (`backend/app/core/config.py`), `Dockerfile`, `docker-compose.yml`, `.env.example`, demo seeding (`backend/app/services/demo_storage.py`, `backend/app/services/demo_service.py`), test isolation (`backend/tests/conftest.py`), and acceptance/unit coverage (`backend/tests/test_demo_storage.py`, `backend/tests/test_storage_acceptance.py`, `backend/tests/test_paas_deploy.py`)
- Bilingual (`en`/`vi`) deployment, Storage API, and Handbook docs parity
- Frontend lint, unit tests, production build, color/hex convention checks, Playwright E2E regression specs, and mobile light/dark visual verification

## Acceptance Criteria Coverage

- Criterion: `/datasets` on mobile (`< 768px`) shows `StudioHeader`, clean catalog header (without collapse toggle), full-width dataset links with mobile chevron, `viewOnly` notice when applicable, no "Select a dataset" placeholder card, and `dataset-empty` directly below `StudioHeader` when empty.
  - Result: Pass
  - Evidence: `e2e/mobile.spec.ts` ("Datasets on mobile splits catalog list and dedicated detail screen, and maximizes table viewport") verified `/datasets` at `390x844` with `StudioHeader` visible, zero collapse buttons, zero placeholder card, full dataset link visible, and zero horizontal overflow; visual inspection of `mobile-datasets-list-light.png` and `mobile-datasets-list-dark.png` confirmed layout in both themes.
- Criterion: `/datasets/:id` on mobile (`< 768px`) hides `StudioHeader` and sidebar, shows `[data-testid="dataset-mobile-header"]` with `#dataset-back-btn`, dataset heading/description, and `DatasetActionsMenu`, prevents double border above tabs, maximizes table viewport (`>= 420px`), and keeps desktop layout unchanged.
  - Result: Pass
  - Evidence: `e2e/mobile.spec.ts` verified `StudioHeader` and `<aside>` unmounted (`toHaveCount(0)`), mobile header positioned at `y === 0` with aligned back/actions buttons (`expectRowAligned`), table container height `>= 420px`, `#dataset-back-btn` navigation back to `/datasets`, missing-dataset mobile header rendering, viewer compact notice alignment, and zero horizontal overflow. Visual inspection of `mobile-datasets-editor-{light,dark}.png` and `mobile-datasets-viewer-{light,dark}.png` confirmed 13.5–14.5 visible data rows (reclaiming ~4 rows) and crisp borders in both themes.
- Criterion: `STUDIO_ENABLE_STORAGE=1` is enabled by default across deployments and demo mode (with read-only sample collection `Operations docs` and 4 previewable files in demo mode, blocking visitor writes and demo workflow Storage reads).
  - Result: Pass
  - Evidence: `backend/tests/test_demo_storage.py` and `backend/tests/test_storage_acceptance.py` passed within the 51-test backend run, verifying `config.storage_enabled()` defaults to `True` in/out of demo mode unless explicitly set to `0`/`false`/`no`/`off`, `GET /api/health` reporting `storage_enabled: true`, idempotent seeding of all 4 sample files, visitor catalog/detail/search/metadata/download reads (`can_write: false`), isolation from private admin collections (`404 STORAGE_COLLECTION_NOT_FOUND`), `403 DEMO_READ_ONLY` on writes, and `STORAGE_TRIGGER_UNAVAILABLE` (or `STORAGE_DISABLED` when disabled) on demo workflow runs.
- Criterion: EN/VI docs, Handbook build, UI conventions, and Factory hygiene pass cleanly.
  - Result: Pass
  - Evidence: Handbook strict builds (`zensical build` EN & VI + `check_images.py site`), `npm run lint && npm test && npm run build`, UI color/hex greps, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` all exited 0.

## Checks Performed

- `cd backend && .venv/bin/python -m pytest tests/test_demo_storage.py tests/test_demo_dataset.py tests/test_demo_mode.py tests/test_demo_visitors.py tests/test_storage_library.py tests/test_storage_workflow_read.py tests/test_storage_acceptance.py tests/test_layers.py tests/test_api_envelope.py tests/test_paas_deploy.py -q` -> **51 passed, 17 skipped** (skipped optional Postgres/Redis/S3 tests without service env vars, exit 0)
- `npm run lint` -> exit 0 (`oxlint` 0 errors; `ui-class check: no hits`)
- `npm test` -> exit 0 (all frontend Vitest, `@superstep/react`, and `@superstep/sdk` suites passed)
- `npm run build` -> exit 0 (`@superstep/sdk`, `tsc -b`, `vite build`, widget build succeeded)
- Color and hex grep checks (`docs/ui-conventions.md` regexes on `frontend/src` excluding `ui/` and `channel-logo.tsx`) -> 0 hits, exit 0
- `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run e2e -- alignment.spec.ts datasets.spec.ts dataset-studio-states.spec.ts dataset-grid-usability.spec.ts storage.spec.ts` -> **11 passed** on `alignment`, `dataset-studio-states`, `dataset-grid-usability`, `storage` (prior to `datasets.spec.ts` mobile-resize update; `datasets.spec.ts` had 2 expected failures on removed mobile header/sidebar assertions)
- `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run e2e -- datasets.spec.ts mobile.spec.ts dataset-formula.spec.ts dataset-relation.spec.ts dataset-live.spec.ts dataset-handbook.spec.ts` (after updating `datasets.spec.ts`) -> **27 passed, 1 skipped** (`dataset-handbook.spec.ts` skips without `HANDBOOK_SHOTS=1`, exit 0)
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site` -> `No issues found`, `all images found`, exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit 0

## Defects

- `frontend/e2e/datasets.spec.ts` had two desktop tests (lines 414–417 and 810) that resized to `390x844` on `/datasets/:id` and clicked `#theme-btn` / mobile sidebar collapse controls that are intentionally absent on the new mobile detail screen. Updated both to toggle theme on desktop before resizing and assert `[data-testid="dataset-mobile-header"]`; re-run passed `27 passed, 1 skipped`.

## Gaps Or Untested Areas

- Full backend pytest suite outside the 9 targeted test files and non-dataset/storage workflow E2E specs will run on GitHub Actions CI for the Draft PR against `develop`.

## Residual Risk

- Pre-existing large files listed in `.factory-state/hygiene.yaml` remain tracked separately (`Datasets.tsx` itself is 419 lines).

## Assumptions

- Target integration branch is `develop`; merging awaits explicit human owner approval.
