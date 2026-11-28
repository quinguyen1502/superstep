# Review

## Metadata

- Project: superstep
- Review ID: REV-0367
- Task ID: TASK-0378
- Reviewer: Codex
- Created: 2026-11-29
- Updated: 2026-11-29
- Outcome: approved by owner

## Scope

Reviewed manifest construction, credentials sent by generated Python, SQLite and PostgreSQL edge integrity, setup and snapshot semantics, and the Studio export dialog.

## References

- [Task](../tasks/done/TASK-0378-dataset-relation-python-export.md)
- [Plan](PLAN-0020-dataset-formulas-and-relations.md)
- [Architecture](ARCH-0004-dataset-formulas-and-relations.md)
- [QA](QA-0367-TASK-0378-dataset-relation-python-export.md)

## Findings

### Blocking

- No blocking findings.

### Non-Blocking

- Export visits each target Dataset through the caller's Studio visibility and assigns a portable alias. Connected deployment resolves the aliases and checks that the target and source point to the same server. Only the write's affected targets supply read tokens to the request.
- Standalone stores link IDs in indexed, foreign-key-protected edges. Writers lock Dataset definitions in ID order. Target deletion and link creation cannot both succeed. Row and link updates share the receipt transaction and preserve no-op revisions.
- Setup validates the destination type and location before writing. It restores selected rows before validating and adding edges, so cyclic dependencies can be restored in a single transaction. Existing rows and their links survive repeated setup.
- Python requires the same normalized PostgreSQL DSN or resolved SQLite path for a Relation. Legacy writers should be upgraded before sharing Relation-aware standalone storage.

## Review Decision

Review found no blockers. The owner approved merging PR #439 into develop on 2026-11-29. Final-head CI gates integration.
