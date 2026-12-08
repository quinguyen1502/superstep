# Task

## Metadata

- Project: superstep
- Task ID: TASK-0378
- Title: Export Dataset Relations to Python projects
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-11-29
- Updated: 2026-11-29
- Requirement IDs: REQ-0102
- Design IDs: DES-0008
- Architecture IDs: ARCH-0004

## Objective

Export workflows with Relation columns to Python and preserve their links in Connected or standalone environments.

## Dependencies

- [Relation Connected API and runtime](../done/TASK-0377-dataset-relation-connected.md)
- PR #438 merged into develop at 69e871b5. PR #439 was rebased onto that commit.

## Scope

- Export a portable binding alias for each Relation target, with its own deployment settings and explicit snapshot selection.
- Resolve Connected dependencies on the same server and forward the target read credential only for a link write.
- For standalone SQLite and PostgreSQL, require both bindings in the same database and enforce indexed link integrity in the row and receipt transaction.
- Restore an explicitly selected snapshot without touching existing rows. Resolve link identities against explicitly selected or preloaded target rows. Roll back an invalid relation component without partial row imports.
- TypeScript runtime parity is a subsequent task.

## Acceptance Criteria

- Exported files omit Studio dataset IDs and credentials. Relation dependencies have compatible target contracts and the required deployment settings.
- Mismatched backends, distinct databases and invalid targets fail closed. Valid link writes, filters, replay, unlink and target deletion respect row identity, revision and receipt rules.
- Separate snapshot consent is enforced. Linked snapshots restore atomically, including cyclic dependencies. Repeating setup is idempotent.
- Existing Python exports and generated clients keep working.

## Validation Plan

Exercise downloaded exports, generated standalone adapters and Connected calls on SQLite and PostgreSQL. Run project snapshot, Formula, relation, layer and envelope regressions, frontend checks if touched, and Factory hygiene.

## Related Artifacts

- [Plan](../../artifacts/PLAN-0020-dataset-formulas-and-relations.md)
- [Requirement](../../artifacts/REQ-0102-dataset-formulas-and-relations.md)
- [Design](../../artifacts/DES-0008-dataset-formulas-and-relations.md)
- [Architecture](../../artifacts/ARCH-0004-dataset-formulas-and-relations.md)
- [Decision](../../decisions/DEC-0102-dataset-formula-relation-storage.md)

- [Review](../../artifacts/REV-0367-TASK-0378-dataset-relation-python-export.md)
- [QA](../../artifacts/QA-0367-TASK-0378-dataset-relation-python-export.md)

## Activity Log

- 2026-11-29: The owner requested continuing PLAN-0020. Work is explicitly stacked on the verified Connected contract while its separate merge decision is pending.
- 2026-11-29: Review found no blockers and local QA passed. Prepared the dependent task for stacked review.
- 2026-11-29: The stacked draft passed 21 CI checks. Rebased the same implementation onto develop after the dependency merged. CI on the new head and owner approval gate integration.
- 2026-11-29: The owner approved merging PR #439. All 23 CI results passed on reviewed head 4ac32255. Final-head CI gates merge.
