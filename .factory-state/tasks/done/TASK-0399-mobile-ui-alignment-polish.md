# Task

## Metadata

- Project: superstep
- Task ID: TASK-0399
- Title: Polish mobile UI alignment, Alert icon centering, inline FilterBar selects, Studio MCP copy button, and mobile Storage UX
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-09
- Updated: 2026-12-09
- Priority: P1
- Size: M
- Architecture IDs: DEC-0008, DEC-0104

## Objective

Address the 6 mobile and UI polish items reported by the owner and fix matching patterns across the codebase:

1. **Global Alert icon vertical alignment (`packages/react/src/ui/alert.tsx`) + status banner (`frontend/src/pages/Approvals.tsx`)**: Align Alert leading icons vertically with the first line of `text-sm` descriptions (single-line, multi-line, and titled) using grid spacing (`my-0.5`, and `my-0` when direct description is `text-xs`) instead of per-call-site translation offsets, and match `Approvals.tsx` `#inbox-sent` multi-line icon alignment with `ProfileSection.tsx` and `PasswordReset.tsx`.
2. **Inline Settings FilterBar selectors on mobile (`frontend/src/components/settings/filter-bar.tsx`)**: Render the two filter `<SelectTrigger>` controls side-by-side in a 2-column mobile grid (`grid-cols-2 sm:contents`) across Audit log, Channels, and Activity while keeping desktop layout unchanged.
3. **Studio MCP code block copy button placement (`frontend/src/components/studio-mcp-card.tsx`)**: Move `<CodeBlockCopyButton>` into the top-right corner inside the code content area with right padding (`pr-10`) so wrapping client tabs never push the copy button onto an awkward header row, and comply with UI class rules on the endpoint row.
4. **Rebalanced Mobile Datasets list layout (`frontend/src/pages/Datasets.tsx`)**: Match page title scale (`text-2xl`), clean shadcn `<Alert>` notice spacing, and framed grouped cards on mobile list view while preserving the compact mobile detail header and desktop collapsible sidebar.
5. **Mobile Storage 2-screen flow and aligned UI/UX (`frontend/src/pages/Storage.tsx`, `frontend/src/components/storage/storage-collection-panel.tsx`, `en.json`, `vi.json`)**: Mirror the Datasets mobile list + dedicated compact `h-14` mobile detail screen (hiding `StudioHeader` on detail, adding back-to-storage navigation, compact upload/actions controls, inline Search + List/Grid toolbar, and vertically centered Search icon).

## Acceptance Criteria

- `packages/react/src/ui/alert.tsx` aligns leading SVG icons with the first line of single-line and multi-line `AlertDescription` (`my-0.5` on default `text-sm`, `my-0` on direct `.text-xs`), verified in Playwright on Profile `#password-read-only` within 1.5px vertical center tolerance.
- `frontend/src/pages/Approvals.tsx` `#inbox-sent` uses `items-start` with `mt-0.5` on `<CircleCheck>` consistently with `PasswordReset.tsx` and `ProfileSection.tsx`.
- `frontend/src/components/settings/filter-bar.tsx` displays 2 filters side-by-side (`Math.abs(y1 - y2) <= 1`) on `390x844` mobile in Audit log, Channels, and Activity with zero horizontal overflow (`scrollWidth <= 390`), while preserving `sm:contents` desktop row layout.
- `frontend/src/components/studio-mcp-card.tsx` places `#studio-mcp-copy-snippet` inside the top-right corner of the code block content area (`pr-10` clearance), keeps `#studio-mcp-endpoint` + `#studio-mcp-copy-url` aligned cleanly without hand-set icon sizes inside `<Button>`, and wraps cleanly on mobile.
- Mobile `/datasets` list shows a balanced `text-2xl` heading + `+` button, full-width framed `<Alert id="dataset-view-only">` notice when read-only, and framed `rounded-lg border bg-card` grouped dataset cards with aligned left edges (`16px`) and zero horizontal overflow; `/datasets/:id` mobile detail and desktop layouts preserve all existing behaviors.
- Mobile `/storage` renders a balanced catalog list screen with `StudioHeader`, and `/storage/:id` hides `StudioHeader` and `<aside>` in favor of a `56px` `[data-testid="storage-mobile-header"]` (`#storage-back-btn` -> `/storage`, title + usage subtitle, compact upload + actions menu), vertically centered Search icon, and inline Search + List/Grid toolbar on mobile.
- EN/VI locales (`backToStorage`) maintain key parity and glossary compliance (`locales.test.ts` passes).
- `npm run build`, `npm run lint`, `npm test`, colour/hex grep checks, Playwright E2E (`storage.spec.ts`, `datasets.spec.ts`, `dataset-studio-states.spec.ts`, `studio-mcp-oauth.spec.ts`, `alignment.spec.ts`), and Factory hygiene/ID checks all pass.

## Validation Plan

- `npm run build`
- `npm run lint`
- `npm test`
- `rg`/grep hard-coded colour and hex checks from `docs/ui-conventions.md`
- `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npm run e2e -- storage.spec.ts datasets.spec.ts dataset-studio-states.spec.ts studio-mcp-oauth.spec.ts alignment.spec.ts`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- UI Conventions: `docs/ui-conventions.md` (`DEC-0008`)
- Prior Mobile Task: `.factory-state/tasks/done/TASK-0395-mobile-dataset-detail-and-demo-storage.md`
- Review: `.factory-state/artifacts/REV-0388-TASK-0399-mobile-ui-alignment-polish.md`
- QA: `.factory-state/artifacts/QA-0388-TASK-0399-mobile-ui-alignment-polish.md`

## Activity Log

- 2026-12-09: Owner uploaded 6 annotated mobile screenshots requesting fixes for datasets mobile list balance, storage mobile UI/UX, profile alert icon-text alignment, inline selectors in Audit log & Channels, and Studio MCP copy button inside code block, plus checking similar spots across the app.
- 2026-12-09: Allocated `TASK-0399`, `REV-0388`, `QA-0388` and created task in `todo/` prior to `factory ready` check.
- 2026-12-09: Implemented all fixes, validated (build, lint, unit tests, Playwright), wrote REV-0388 and QA-0388, moved to review on a Draft PR.
- 2026-12-09: Owner approved merging the PR into develop; moved the task to done on the same PR.
