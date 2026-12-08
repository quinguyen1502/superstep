# Task

## Metadata

- Project: superstep
- Task ID: TASK-0387
- Title: Fix mobile UI/UX issues and unify StudioHeader
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-02
- Updated: 2026-12-02
- Priority: P1
- Size: M
- Architecture IDs: DEC-0008, DEC-0104

## Objective

Resolve the three mobile UI/UX issues identified in the owner review screenshots and unify top navigation chrome across Studio pages:
1. Increase `#demo-try` ("Try the demo") button contrast inside `<CardFooter>` on the Sign-in page (`Auth.tsx`) using `variant="outline"`.
2. Unify duplicated top `<header>` bars across `Workflows`, `Datasets`, `Storage`, `Approvals`, and `SettingsPage` into one shared `<StudioHeader>` component with consistent mobile vertical padding, resource navigation wrapping (`StudioResourceNav`), and utility controls.
3. Reclaim mobile data-table viewport space on `Datasets` (and `Storage` catalog parity) by auto-collapsing the catalog sidebar on `<md` when viewing an item, compacting the mobile `viewOnly` banner and dataset heading, and extracting a responsive `DatasetGridToolbar` that groups secondary tools into a single mobile popover while preserving all desktop toolbar controls and keyboard shortcuts.

## Acceptance Criteria

- `#demo-try` in `frontend/src/pages/Auth.tsx` uses `variant="outline"` so its border and background contrast cleanly against `<CardFooter>` (`bg-muted/50`) in both light and dark modes.
- Shared `frontend/src/components/studio-header.tsx` (`<StudioHeader>`) replaces duplicated headers in `Workflows.tsx`, `Datasets.tsx`, `Storage.tsx`, `Approvals.tsx`, and `SettingsPage.tsx`, with `PendingBadge`, `NotificationBell`, `LanguageSwitcher`, `ThemeToggle`, and `UserMenu` on all five pages and consistent mobile padding (`max-md:py-2.5` + `gap-y-2`).
- `StudioResourceNav` always applies `max-md:order-last max-md:basis-full` regardless of `showStorage` so mobile wrapping stays uniform whether Storage is enabled or not.
- Opening `/datasets/:id` (or `/storage/:id`) on mobile (`< 768px`) without an explicit sidebar preference auto-collapses the catalog sidebar by default, and selecting a catalog item on mobile collapses the catalog without overwriting desktop `localStorage`.
- `Datasets.tsx` renders an expandable 1-line `viewOnly` notice toggle on mobile (keeping full text in `#dataset-view-only`) and a compact heading/description block on mobile.
- Extracted `frontend/src/components/datasets/dataset-grid-toolbar.tsx` compacts the mobile grid toolbar into search + add-row plus `Filter`, `Sort`, `Columns`, and the unified `Grid layout` popover (`Row height`, `Freeze columns`, `Group by`, `Summary`, `Clipboard`) while keeping all desktop controls unchanged, keeping `dataset-grid.tsx` shrinking cleanly, and increasing mobile `[data-slot="table-container"]` floor height to `max(60dvh, var(--dataset-scroll-height, 100dvh))`.
- Matching EN and VI i18n keys (`dataset.showNotice`, `dataset.hideNotice`) are added to `frontend/src/locales/{en,vi}.json` following `vi-glossary.md`, passing `npm test` (`locales.test.ts`).
- `npm run lint` (`lint:ui`), `npm test`, `npm run build`, colour/hex grep checks, Playwright E2E specs (`mobile.spec.ts`, `alignment.spec.ts`, `datasets.spec.ts`, `dataset-studio-states.spec.ts`, `dataset-grid-usability.spec.ts`, `dataset-live.spec.ts`, `storage.spec.ts`), and `factory validate --only hygiene` / `factory ids check --ref origin/develop` all pass.

## Validation Plan

- `cd frontend && npm run lint`
- `cd frontend && npm test`
- `cd frontend && npm run build`
- UI convention colour/hex grep checks (`docs/ui-conventions.md`)
- `cd frontend && npx playwright test e2e/mobile.spec.ts e2e/alignment.spec.ts e2e/datasets.spec.ts e2e/dataset-studio-states.spec.ts e2e/dataset-grid-usability.spec.ts e2e/dataset-live.spec.ts e2e/storage.spec.ts`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- UI Conventions: `docs/ui-conventions.md` (`DEC-0008`)
- Review: `.factory-state/artifacts/REV-0376-TASK-0387-studio-mobile-ui-ux.md`
- QA: `.factory-state/artifacts/QA-0376-TASK-0387-studio-mobile-ui-ux.md`

## Activity Log

- 2026-12-02: Owner approved starting PR 2 from the post-`v0.14.0` UI/UX audit.
- 2026-12-02: Allocated `TASK-0387`, `REV-0376`, `QA-0376` and created branch `factory/task-0387-studio-mobile-ui-ux` from `develop`.
- 2026-12-02: Implemented Auth outline demo button contrast, unified `<StudioHeader>` and responsive `<StudioResourceNav>`, mobile catalog auto-collapse (`Datasets` and `Storage`), compact/expandable mobile notices, unified `DatasetGridToolbar` (`Grid layout` popover), and mobile Playwright tests (`REV-0376`, `QA-0376`). Ready for owner review on Draft PR against `develop`.
- 2026-12-02: Owner approved merging PR #448 into develop; moved task to done on the same PR.
