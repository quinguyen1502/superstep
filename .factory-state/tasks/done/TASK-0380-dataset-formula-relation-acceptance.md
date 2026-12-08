# Task

## Metadata

- Project: superstep
- Task ID: TASK-0380
- Title: Accept Dataset Formula and Relation across Studio and exports
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-11-29
- Updated: 2026-11-29
- Requirement IDs: REQ-0102
- Design IDs: DES-0008
- Architecture IDs: ARCH-0004

## Objective

Verify the Support tickets and Companies scenario across supported surfaces and document operations, preview rollout and rollback.

## Dependencies

- [Connected and workflow runtime](../done/TASK-0377-dataset-relation-connected.md)
- [Python export](../done/TASK-0378-dataset-relation-python-export.md)
- [TypeScript export](../done/TASK-0379-dataset-relation-typescript-export.md)
- The TypeScript dependency PR #440 merged into develop at 07169b62. PR #441 was rebased onto that commit.

## Scope

- Exercise the same team-owned tickets and companies through Studio, Viewer access and CSV, a workflow write, and Connected and standalone Python and TypeScript projects.
- Use indexed existence predicates for Relation filters after measuring PostgreSQL query latency. Preserve exact identity, null and access semantics.
- Run focused migration, gates, dataset access, integrity and parity checks. Record desktop and mobile, EN/VI and light/dark Studio evidence.
- Benchmark the same scalar query baseline and Formula or Relation reads on 10,000 rows per dataset, a 25,000-row backfill and contended writes on SQLite and PostgreSQL.
- Update the existing EN/VI Dataset and export handbook and API guidance. Document backup, preview steps, proposed budgets, rollout decision and rollback. The application default stays at preview configuration pending the owner rollout decision.

## Acceptance Criteria

- Materialized Formula values and Relation identities agree across all authoring, calculation, CSV, workflow and deployment surfaces.
- A renamed target label refreshes. A Viewer can read and export with scope but cannot edit. A linked target is protected from deletion until the link is cleared.
- Backfill, query and lock measurements on both databases are reproducible and compared with the scalar baseline. Any rollout thresholds or unresolved decisions are explicit.
- Strict EN/VI handbook builds, UI evidence and CI are recorded.

## Validation Plan

Run the integrated team scenario, existing Formula and Relation coverage, the opt-in performance probe and Studio Playwright cases, EN/VI handbook checks and Factory hygiene.

## Related Artifacts

- [Plan](../../artifacts/PLAN-0020-dataset-formulas-and-relations.md)
- [Requirement](../../artifacts/REQ-0102-dataset-formulas-and-relations.md)
- [Design](../../artifacts/DES-0008-dataset-formulas-and-relations.md)
- [Architecture](../../artifacts/ARCH-0004-dataset-formulas-and-relations.md)
- [Decision](../../decisions/DEC-0102-dataset-formula-relation-storage.md)

- [Review](../../artifacts/REV-0369-TASK-0380-dataset-formula-relation-acceptance.md)
- [QA](../../artifacts/QA-0369-TASK-0380-dataset-formula-relation-acceptance.md)

## Activity Log

- 2026-11-29: The owner asked to continue. Work is explicitly stacked on the TypeScript PR while its separate merge approval is pending.
- 2026-11-29: Filed combined acceptance and optimized Relation filtering after the database benchmark. Local backend, Studio and bilingual handbook verification passed. Default enablement remains a rollout decision.
- 2026-11-29: The stacked draft passed 22 CI checks. Rebased the reviewed implementation onto develop after the TypeScript dependency merged. Integration CI and owner approval gate merge.
- 2026-11-29: The owner approved merging PR #441 into develop. The rebased review head passed 25 CI checks. Final-head CI gates merge. Default feature enablement remains a separate decision.
