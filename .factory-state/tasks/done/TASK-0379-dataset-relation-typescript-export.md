# Task

## Metadata

- Project: superstep
- Task ID: TASK-0379
- Title: Export Dataset Relations to TypeScript projects
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-11-29
- Updated: 2026-11-29
- Requirement IDs: REQ-0102
- Design IDs: DES-0008
- Architecture IDs: ARCH-0004

## Objective

Give TypeScript project exports the same portable Relation contract and integrity guarantees as Python.

## Dependencies

- [Relation Connected API and runtime](../done/TASK-0377-dataset-relation-connected.md)
- [Python export parity](../done/TASK-0378-dataset-relation-python-export.md)
- PR #439 merged into develop at ab29171d. This task was rebased onto that commit.

## Scope

- Reuse the portable target aliases and project dialog from Python. The Connected TypeScript adapter resolves target deployment IDs and supplies target credentials on link writes.
- Store optional single-target edges separately from SQLite and PostgreSQL row payloads. Hold the relevant definition locks through writes, deletes and receipts. Preserve identifier-only outputs and Agent write restrictions.
- Validate a common storage location and distinct IDs before setup or access. Restore only each selected snapshot and resolve linked rows atomically, including cycles.
- Cover generated projects on Deno and Node where possible. End-to-end acceptance and default rollout remain a separate plan item.

## Acceptance Criteria

- Python and TypeScript exports agree on the portable manifest and snapshot contract without embedded Studio IDs or credentials.
- Both standalone databases support authorized identity reads and filters, link changes, retry, nulls, target deletion safeguards and rollback.
- Connected writes send target credentials to one configured instance. Reads omit credentials and expose no labels across the Relation.
- Independent snapshots and legacy TypeScript export behavior remain compatible. Mixed locations fail before snapshot writes.

## Validation Plan

Run the common Python and TypeScript Relation export fixtures against SQLite and PostgreSQL. Validate ZIP setup, generated connected transport, concurrency, snapshots, Formula and existing TypeScript regression coverage, Factory hygiene and CI.

## Related Artifacts

- [Plan](../../artifacts/PLAN-0020-dataset-formulas-and-relations.md)
- [Requirement](../../artifacts/REQ-0102-dataset-formulas-and-relations.md)
- [Design](../../artifacts/DES-0008-dataset-formulas-and-relations.md)
- [Architecture](../../artifacts/ARCH-0004-dataset-formulas-and-relations.md)
- [Decision](../../decisions/DEC-0102-dataset-formula-relation-storage.md)

- [Review](../../artifacts/REV-0368-TASK-0379-dataset-relation-typescript-export.md)
- [QA](../../artifacts/QA-0368-TASK-0379-dataset-relation-typescript-export.md)

## Activity Log

- 2026-11-29: The owner approved merging the Python dependency and asked to continue the plan. The TypeScript implementation uses the approved parent head pending its final CI.
- 2026-11-29: Both local validation suites and the Node archive smoke test passed. No unresolved review findings. Parent PR #439 merged and this change is ready for review against develop.
- 2026-11-29: The owner approved merging PR #440 into develop. The reviewed head passed all 24 CI checks. Final-head CI gates merge.
