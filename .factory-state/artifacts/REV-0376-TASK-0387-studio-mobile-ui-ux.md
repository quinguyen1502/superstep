# Review

## Metadata

- Project: superstep
- Review ID: REV-0376
- Task ID: TASK-0387
- Reviewer: Codex Review Agent
- Created: 2026-12-02
- Updated: 2026-12-02
- Outcome: approved for QA

## Review Scope

- Sign-in demo button contrast fix: `frontend/src/pages/Auth.tsx`
- Shared Studio header & responsive resource nav unification: `frontend/src/components/studio-header.tsx`, `frontend/src/components/studio-resource-nav.tsx`, `frontend/src/pages/Workflows.tsx`, `frontend/src/pages/Datasets.tsx`, `frontend/src/pages/Storage.tsx`, `frontend/src/pages/Approvals.tsx`, `frontend/src/pages/settings/SettingsPage.tsx`
- Mobile Datasets & Storage workspace space improvements and toolbar extraction: `frontend/src/pages/Datasets.tsx`, `frontend/src/pages/Storage.tsx`, `frontend/src/components/datasets/dataset-grid-toolbar.tsx`, `frontend/src/components/datasets/dataset-grid.tsx`
- Localization updates: `frontend/src/locales/en.json`, `frontend/src/locales/vi.json`
- Mobile E2E tests: `frontend/e2e/mobile.spec.ts`

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0387-studio-mobile-ui-ux.md`
- `docs/ui-conventions.md` (`DEC-0008`)
- `.factory-state/standards/coding.md`
- `.factory-state/standards/architecture.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- `frontend/src/components/datasets/dataset-grid.tsx` remains above the 600-line hygiene limit in `max_file_lines_skip_paths` (reduced from 1,449 lines to 1,413 lines after extracting `dataset-grid-toolbar.tsx`), with broader decomposition queued for the dedicated architecture refactoring phase.

## Standards And Architecture Alignment

- **Module cohesion and size**: Extracted `dataset-grid-toolbar.tsx` (180 lines) and `studio-header.tsx` (23 lines); all newly created files sit far below the 400-line soft trigger and 600-line hygiene limit.
- **Shared-primitive reuse**: Eliminated 5 duplicated `<header>` blocks across `Workflows`, `Datasets`, `Storage`, `Approvals`, and `SettingsPage` via `<StudioHeader>`; unified mobile secondary table options into the existing `Grid layout` popover (`DatasetGridToolbar`); used shadcn/ui controls (`Button`, `Popover`, `Select`, `Separator`, `DropdownMenu`, `InputGroup`) with theme tokens only.
- **Runtime/dependency boundaries & CWD-independent paths**: Frontend-only UI changes; no CWD usage or backend layer changes.
- **Sibling surface consistency**: Mobile catalog auto-collapse (`Datasets.tsx`) was applied with parity to `Storage.tsx`, while header unification (`PendingBadge`, `NotificationBell`, `LanguageSwitcher`, `ThemeToggle`, `UserMenu`, `max-md:py-2.5`) now covers all five Studio shell pages.
- **UI Conventions Checklist (`docs/ui-conventions.md`)**:
  - [x] No custom widget where shadcn has a component.
  - [x] Color token grep check (`frontend/src --exclude-dir=ui`) returned zero hardcoded palette/white/black classes.
  - [x] Hex color grep check (`*.tsx`, excluding `ui/` and `channel-logo.tsx`) returned zero hits.
  - [x] No delete/remove/revoke/unlink flows added or altered.
  - [x] No node template fields added.
  - [x] No semantic warning/alert icon colors downgraded.
  - [x] Vietnamese strings (`dataset.showNotice`, `dataset.hideNotice`) follow `vi-glossary.md` and pass `locales.test.ts`.
  - [x] Row controls share default shadcn size variants; `npm run lint` (`lint:ui --strict`) reported `ui-class check: no hits` and 0 errors.
  - [x] Node Config tabs unchanged.
  - [x] Screenshots captured and inspected in both light and dark modes at mobile width (`390×844`).

## Validation Review

- Verified `npm run lint` (`oxlint` + `check-ui-classes.mjs --strict`), `npm test` (44 files / 195 tests), `npm run build`, and Playwright E2E coverage across `mobile`, `alignment`, `datasets`, `dataset-studio-states`, `dataset-grid-usability`, `dataset-live`, and `storage`.

## Review Decision

Approved for QA.
