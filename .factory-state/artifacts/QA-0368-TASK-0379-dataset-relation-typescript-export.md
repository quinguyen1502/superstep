# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0368
- Task ID: TASK-0379
- QA Owner: Codex
- Created: 2026-11-29
- Updated: 2026-11-29
- Outcome: local acceptance passed

## Acceptance Coverage

- Shared Python and TypeScript tests check the portable manifest, absence of embedded identifiers and secrets, target credentials only on Connected writes, replay after transport errors and source-only identity reads.
- Standalone cases cover distinct database settings, invalid targets, no-op revisions, unlink, identifiers-only outcomes, filters and summaries. Concurrent link and target deletion commit only one of the competing outcomes on SQLite and PostgreSQL.
- The generated ZIP is tested directly on Deno using its listed dependencies. Snapshot cases check separate consent, links across cyclic dependencies, repeat setup and rollback when a target does not exist.
- A Node 22.12 smoke test ran the ZIP setup through a symlink with the documented experimental SQLite mode, then wrote and filtered a Relation. Deno typechecked the generated TypeScript.

## Results

- 35 export ZIP, shared Relation, snapshot, layer and envelope cases passed.
- 58 existing TypeScript, Formula and Connected/project export regressions passed.
- PostgreSQL 17.12, Redis 7.2.5 and Deno 2.9.6 were used in the local matrix.

## Gaps And Follow-Up

- Broad cross-surface acceptance, performance evidence, handbook translations and default rollout remain in the plan.

## QA Decision

Local acceptance and 24 CI checks passed on reviewed head 3c93ff64. The owner approved merge. Run the required checks on the final PR head.
