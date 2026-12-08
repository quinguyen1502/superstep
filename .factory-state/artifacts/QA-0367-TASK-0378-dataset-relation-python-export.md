# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0367
- Task ID: TASK-0378
- QA Owner: Codex
- Created: 2026-11-29
- Updated: 2026-11-29
- Outcome: local acceptance passed

## Acceptance Coverage

- Generated project ZIPs use portable aliases and leave Studio IDs, tokens and unselected row data out of the archive. Connected requests resolve deployment IDs, fail before network access for mismatched servers and include the target credential only when needed for a write.
- Standalone SQLite and PostgreSQL tests cover mismatched database settings, invalid row IDs, link creation, replacement and unlink, identity filters, empty count, replay, identifiers-only results, and target deletion racing link creation.
- Snapshot tests exercise independent selection, rejection when a target is absent, rollback, cyclic dependencies, repeated setup and live projection after restore.
- Playwright validates that related bindings share a backend choice, snapshot consent remains independent, and the ZIP download uses the selected parameters. Captured and reviewed light and dark mode. The dialog uses shared shadcn controls and English and Vietnamese translations.

## Results

- Backend matrix with PostgreSQL 17.12, SQLite and Redis 7.2.5 passed 98 tests, including regressions for Python and TypeScript export, Formula, Connected Relation, snapshots, layers and envelope.
- Workspace production build and lint passed. JavaScript workspace tests passed 331 cases, including locale checks.
- Eight Playwright cases passed across the Relation and Code export specs.

## Gaps And Follow-Up

- This task adds Python Relation export. TypeScript Relation runtime and final cross-surface acceptance are separate planned work.
- All 21 checks passed on the stacked draft. The reviewed head targeting develop passed all 23 CI results.

## QA Decision

Local acceptance and CI passed on reviewed head 4ac32255. The owner approved merge. Run the required checks again on the final head.
