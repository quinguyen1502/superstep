# Decision

- Decision ID: DEC-0104
- Project: superstep
- Status: approved architectural/governance direction for TASK-0386
- Created/Updated: 2026-12-02
- Related: TASK-0386, DEC-0092

## Decision

1. Sync vendored `.factory/` in copy mode to `quinguyen1502/sw-ai-factory` commit `f367805` (from `cd2e3f5`) and regenerate tool skills (`audit-architecture`, `cleanup-branches`, `task-review`) via `factory skills apply`.
2. Configure `production_branch: main` alongside `integration_branch: develop` in `.factory-state/factory.yaml` to match the repository's existing `develop` -> `main` promotion model.
3. Replace the `Unknown` placeholders in `.factory-state/standards/coding.md` and `.factory-state/standards/architecture.md` with Superstep's enforced layer rules, shared primitives, file size budgets (400-line soft review trigger, 600-line hard limit), runtime boundaries, and sibling surface contracts.
4. Enable `max_file_lines: 600` (with an explicit `max_file_lines_skip_paths` list for the 24 existing generated/test/grandfathered files exceeding 600 lines) and `forbidden_patterns` (`os.getcwd`/`Path.cwd` in `backend/app/*`, `process.cwd` in `browser-worker/src/*` and `packages/*`, and `window.confirm` in `frontend/src/*` and `packages/*`) in `.factory-state/hygiene.yaml`.

## Rationale And Tradeoffs

- Setting `max_file_lines: 600` and `forbidden_patterns` immediately blocks newly introduced oversized files and forbidden anti-patterns in `factory validate --only hygiene` without failing CI on pre-existing large modules or mixing risky product refactors into a governance/framework sync PR.
- Splitting `max_file_lines_skip_paths` into generated/dashboard/changelog/existing-tests versus grandfathered source files makes remaining modularization targets transparent and auditable for dedicated refactoring PRs.
- Populating `.factory-state/standards/coding.md` and `architecture.md` satisfies Factory's architectural review and `audit-architecture` inputs using existing, verified repository standards (`docs/backend-architecture.md`, `docs/ui-conventions.md`, `AGENTS.md`).

## Alternatives Considered

- Leave `max_file_lines` disabled until all 14 source files > 600 lines are refactored: rejected because new oversized files could still be added in the meantime.
- Refactor oversized product modules in the same PR as the Factory sync: rejected to keep PR scope clean, isolated, and reversible.
