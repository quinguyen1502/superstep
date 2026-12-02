# Task

## Metadata

- Project: superstep
- Task ID: TASK-0389
- Title: Decompose DatasetGrid into cohesive modules under the 600-line budget
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-02
- Updated: 2026-12-02
- Priority: P2
- Size: M
- Architecture IDs: DEC-0104

## Objective

Decompose `frontend/src/components/datasets/dataset-grid.tsx` (1,413 lines) into cohesive modules under the 600-line hard limit (targeting <=460 lines per module) with zero behavior change, add unit tests for shared grid layout helpers, and remove `frontend/src/components/datasets/dataset-grid.tsx` from `.factory-state/hygiene.yaml` `max_file_lines_skip_paths`.

## Acceptance Criteria

- `frontend/src/components/datasets/dataset-grid.tsx` (reduced from 1,413 to 454 lines) and every extracted module (`dataset-grid-shared.ts`, `use-dataset-grid-layout.ts`, `use-dataset-grid-snapshot.ts`, `use-dataset-grid-clipboard.ts`, `use-dataset-grid-editor.ts`, `dataset-grid-header.tsx`, `dataset-grid-cell.tsx`, `dataset-grid-draft-row.tsx`, `dataset-grid-footer.tsx`) stay strictly under 600 lines with zero new `oxlint` warnings and zero `check-ui-classes.mjs --strict` hits.
- `.factory-state/hygiene.yaml` removes `frontend/src/components/datasets/dataset-grid.tsx` from `max_file_lines_skip_paths`, leaving zero grandfathered frontend source files.
- `frontend/src/lib/__tests__/dataset-grid-shared.test.ts` covers `computeDatasetGridLayout`, `readDatasetGridLayout`, and `canEditDatasetCell`.
- Existing dataset DOM contracts (`data-testid`, `data-dataset-*`, `aria-*`, focus, keyboard shortcuts, virtualization, live snapshot sync, clipboard/undo, and pagination) remain unchanged.
- `npm run lint`, `npm test`, `npm run build`, Playwright dataset E2E suites, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` all pass.

## Validation Plan

- `wc -l frontend/src/components/datasets/dataset-grid*.ts* frontend/src/components/datasets/use-dataset-grid-*.ts`
- `cd frontend && npm run lint && npm test && npm run build`
- `cd frontend && PW_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" npx playwright test e2e/datasets.spec.ts e2e/dataset-grid-usability.spec.ts e2e/dataset-live.spec.ts e2e/dataset-relation.spec.ts e2e/dataset-formula.spec.ts e2e/dataset-phase-three.spec.ts e2e/dataset-studio-states.spec.ts e2e/mobile.spec.ts`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Hygiene configuration: `.factory-state/hygiene.yaml`
- Sync & hygiene decision: `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- Architecture standard: `.factory-state/standards/architecture.md`
- Review: `.factory-state/artifacts/REV-0378-TASK-0389-refactor-dataset-grid.md`
- QA: `.factory-state/artifacts/QA-0378-TASK-0389-refactor-dataset-grid.md`

## Activity Log

- 2026-12-02: Owner approved proceeding with PR 4+ refactoring.
- 2026-12-02: Allocated `TASK-0389`, `REV-0378`, `QA-0378`, created branch `factory/task-0389-refactor-dataset-grid` from `develop`, and prepared task definition in `todo/`.
- 2026-12-02: Passed `factory ready` and moved `TASK-0389` to `doing/` to begin `DatasetGrid` decomposition.
- 2026-12-02: Decomposed `dataset-grid.tsx` (1,413 -> 454 lines) into cohesive hooks/components (`dataset-grid-shared.ts`, `use-dataset-grid-layout.ts`, `use-dataset-grid-snapshot.ts`, `use-dataset-grid-clipboard.ts`, `use-dataset-grid-editor.ts`, `dataset-grid-header.tsx`, `dataset-grid-cell.tsx`, `dataset-grid-draft-row.tsx`, `dataset-grid-footer.tsx`), added `dataset-grid-shared.test.ts`, removed `dataset-grid.tsx` from `.factory-state/hygiene.yaml` `max_file_lines_skip_paths`, verified lint, unit tests (45 files / 199 tests), build, 32 Playwright dataset E2E tests, and hygiene checks, and moved `TASK-0389` to `review` (`REV-0378`, `QA-0378`).
- 2026-12-02: Owner approved PR #450 merge; moved `TASK-0389` to `done` and updated `QA-0378` (`passed to done`) for single-commit squash merge into `develop`.
