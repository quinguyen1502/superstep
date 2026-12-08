# Review

## Metadata

- Project: superstep
- Review ID: REV-0366
- Task ID: TASK-0377
- Reviewer: Codex
- Created: 2026-11-29
- Updated: 2026-11-29
- Outcome: approved by owner

## Scope

Reviewed Connected v1 binding compatibility, Dataset and Agent runtime permissions, atomic scalar and Relation writes, CSV mapping, SDK credential handling and public schema generation.

## References

- [Task](../tasks/done/TASK-0377-dataset-relation-connected.md)
- [Plan](PLAN-0020-dataset-formulas-and-relations.md)
- [Architecture](ARCH-0004-dataset-formulas-and-relations.md)
- [QA](QA-0366-TASK-0377-dataset-relation-connected.md)

## Findings

### Blocking

- No blocking findings.

### Non-Blocking

- Mutations acquire source and target Dataset locks in ID order. Connected writes check the current target token hash, read permission, issuer role and membership. Workflow writes check current owner, team share and target read grant. Missing and invalid targets return a generic error without a label or row.
- Edge changes stay in the same transaction as scalar values, revision and receipt. The same link preserves the revision. Receipts store only identifiers and exclude credentials from fingerprints. Replay rechecks capability scope and returns the current source projection.
- CSV keeps Relation out of inferred mappings and requires an existing, explicitly mapped column. Preview reports invalid row IDs by line, and import checks all referenced rows again under lock.
- Dataset nodes accept a literal or state-mapped row ID. Agent tools can read link identities and continue to exclude Relation fields from their write mappings. Public Dataset shares and authenticated label lookup retain their established capability boundaries.

## Review Decision

Review found no blockers. The owner approved merging PR #438 into develop on 2026-11-29. Final-head CI gates integration.
