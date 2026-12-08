# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0376
- Task ID: TASK-0387
- QA Owner: Codex QA Agent
- Created: 2026-12-02
- Updated: 2026-12-02
- Outcome: passed to done

## Validation Scope

Verification of PR 2 mobile UI/UX fixes and Studio header unification:
- `#demo-try` outline contrast on Sign-in (`Auth.tsx`)
- Unified `<StudioHeader>` and responsive `<StudioResourceNav>` across `Workflows`, `Datasets`, `Storage`, `Approvals`, and `SettingsPage`
- Mobile catalog auto-collapse (`Datasets.tsx` and `Storage.tsx`), compact/expandable `viewOnly` banner and heading (`Datasets.tsx`), unified responsive `DatasetGridToolbar` (`Grid layout` popover), and expanded mobile grid viewport (`dataset-grid.tsx`)
- Bilingual (`en`/`vi`) locale parity, alignment/UI-class guardrails, unit tests, production build, light/dark mobile screenshots, and Playwright E2E regression specs

## Acceptance Criteria Coverage

- Criterion: `#demo-try` in `frontend/src/pages/Auth.tsx` uses `variant="outline"` with clean light/dark contrast.
  - Result: Pass
  - Evidence: `e2e/mobile.spec.ts` ("Sign-in demo button uses outline contrast in light and dark themes on mobile") verified `data-variant="outline"` and non-transparent border color; visual inspection of `mobile-auth-demo-light.png` and `mobile-auth-demo-dark.png` confirmed clean card-contrasted borders and backgrounds in both themes.
- Criterion: Shared `<StudioHeader>` replaces duplicated `<header>` blocks across all 5 Studio shell pages with uniform mobile wrapping and utility icons.
  - Result: Pass
  - Evidence: `e2e/mobile.spec.ts` ("StudioHeader unifies utility controls, wrapping, and spacing across Studio pages on phones") verified `#pending-badge`, `#notify-bell`, `>= 8px` top/bottom header padding, and zero horizontal overflow on `/workflows`, `/datasets`, `/storage`, `/approvals`, and `/settings/profile` at `375×812` and `390×844`; `e2e/storage.spec.ts` and `e2e/alignment.spec.ts` passed; light/dark screenshots inspected (`mobile-workflows-header-{light,dark}.png`).
- Criterion: Mobile `Datasets` and `Storage` auto-collapse catalog when opening an item without stored preference, `Datasets` compacts notice/header, and `DatasetGridToolbar` preserves desktop parity while freeing mobile table rows.
  - Result: Pass
  - Evidence: `e2e/mobile.spec.ts` ("Datasets on mobile auto-collapses catalog, compacts controls, and maximizes table viewport") verified auto-collapsed catalog (`aria-expanded="false"`), hidden shortcut icon button, accessible `Filter`/`Sort`/`Columns`/`Grid layout` controls, `[data-slot="table-container"]` height `>= 320px`, viewer `#dataset-view-only` full-text retention + toggle, `expectRowAligned` on the mobile `viewOnly` notice row, and zero horizontal overflow. Visual inspection (`mobile-datasets-viewer-{light,dark}.png`, `mobile-datasets-editor-{light,dark}.png`) confirmed 10-11 visible table rows vs 4 prior and centered icon/text/chevron alignment. Desktop & responsive grid specs (`e2e/datasets.spec.ts` 11/11, `e2e/dataset-grid-usability.spec.ts`, `e2e/dataset-live.spec.ts`, `e2e/dataset-studio-states.spec.ts`) passed cleanly.
- Criterion: EN/VI i18n, UI conventions, and Factory hygiene pass cleanly.
  - Result: Pass
  - Evidence: `npm test` (44 files / 195 tests including `locales.test.ts`), `npm run lint` (`oxlint` + `check-ui-classes.mjs --strict`), color/hex greps, `npm run build`, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` all exited 0.

## Checks Performed

- `cd frontend && npm run lint && npm test && npm run build` -> exit 0 (`oxlint` 0 errors; `ui-class check: no hits`; Vitest `44 passed / 195 passed`; `@superstep/sdk`, `@superstep/react`, `tsc -b`, `vite build`, and widget build succeeded).
- Color & hex literal checks (`docs/ui-conventions.md` regexes on `frontend/src` excluding `ui/` and `channel-logo.tsx`) -> exit 0, zero hits.
- `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npx playwright test e2e/mobile.spec.ts e2e/datasets.spec.ts` (`task-1642`: `e2e/datasets.spec.ts` 11/11 passed; initial `mobile.spec.ts` failed on `{ ok: true }` vs `{ success: true }` mock key), followed after updating `e2e/mobile.spec.ts` by:
  - `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npx playwright test e2e/mobile.spec.ts` -> **6 passed** (46.0s, exit 0, after mobile notice alignment fix & `expectRowAligned` assertion)
  - `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npx playwright test e2e/alignment.spec.ts e2e/dataset-grid-usability.spec.ts e2e/dataset-live.spec.ts e2e/dataset-studio-states.spec.ts e2e/storage.spec.ts` -> **18 passed** (1.9m, exit 0)
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit 0

## Defects

- Caught during first E2E run: `e2e/datasets.spec.ts:816` expected `Grid layout` trigger to remain visible after reloading at `390×844`, and our `mobile.spec.ts` mock used `{ ok: true }` instead of `{ success: true }`. Resolved by unifying mobile table options into the `Grid layout` popover and updating the mock envelope key; both specs passed on re-run.

## Gaps Or Untested Areas

- Full backend pytest suite and unrelated workflow-execution E2E specs (`agent-*.spec.ts`, `code-*.spec.ts`, `handbook.spec.ts`) were not executed locally in this frontend UI PR and will run in GitHub Actions CI on the Draft PR.

## Residual Risk

- Pre-existing oversized source files (`dataset-grid.tsx` at 1,413 lines and siblings in `.factory-state/hygiene.yaml`) remain scheduled for subsequent architecture refactoring PRs.

## Assumptions

- Target integration branch is `develop`. Optional `v0.14.1` backport to `main` awaits explicit owner confirmation.
