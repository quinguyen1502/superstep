# Review

## Metadata

- Project: superstep
- Review ID: REV-0368
- Task ID: TASK-0379
- Reviewer: Codex
- Created: 2026-11-29
- Updated: 2026-11-29
- Outcome: approved by owner

## Scope

Reviewed portable bindings, Connected credential forwarding, TypeScript standalone transaction semantics, snapshot setup from the real archive, and Python and TypeScript conformance.

## References

- [Task](../tasks/done/TASK-0379-dataset-relation-typescript-export.md)
- [Plan](PLAN-0020-dataset-formulas-and-relations.md)
- [Architecture](ARCH-0004-dataset-formulas-and-relations.md)
- [QA](QA-0368-TASK-0379-dataset-relation-typescript-export.md)

## Findings

### Blocking

- No open findings. The ZIP entry point previously checked for initialized storage before running its documented setup command. The export now dispatches explicit setup when invoked as the entry point and preserves startup validation on imports.

### Non-Blocking

- Both export manifests reuse the same portable aliases. The TypeScript Connected adapter resolves physical destination IDs and forwards only the read tokens needed for link writes on the same Superstep URL.
- Standalone edges use foreign keys and a reverse lookup index. Writers lock the affected definitions in a consistent order. The SQLite adapter queues transactions on the same resolved file inside one JavaScript process, while the shared database arbitrates cross-process writers.
- Queries include Relation IDs in projection and filters and use a consistent read transaction. The row payload and receipt exclude link credentials and target labels.
- Setup validates backend and database compatibility before writes. Selected snapshots restore rows before their edges and roll back on a missing target. The shared suite exercises the real ZIP entry point.

## Review Decision

The owner approved merging PR #440 into develop on 2026-11-29. Final-head CI gates integration.
