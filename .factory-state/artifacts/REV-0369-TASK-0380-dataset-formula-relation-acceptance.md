# Review

## Metadata

- Project: superstep
- Review ID: REV-0369
- Task ID: TASK-0380
- Reviewer: Codex
- Created: 2026-11-29
- Updated: 2026-11-29
- Outcome: approved by owner

## Scope

Reviewed the combined support-ticket scenario, PostgreSQL Relation filtering performance, handbook guidance, compatibility evidence and staged rollout recommendation.

## References

- [Task](../tasks/done/TASK-0380-dataset-formula-relation-acceptance.md)
- [Plan](PLAN-0020-dataset-formulas-and-relations.md)
- [Architecture](ARCH-0004-dataset-formulas-and-relations.md)
- [QA](QA-0369-TASK-0380-dataset-formula-relation-acceptance.md)

## Findings

### Blocking

- No open functional findings. The original PostgreSQL probe showed a slow tail when a Relation filter checked a scalar subquery per row. The revised filters test edge existence and the measured tail is lower. Stage the deployment before enabling preview for additional users.

### Non-Blocking

- Equality compares exact target IDs. Negated existence for Does not equal includes rows without a link, preserving the previous semantics. The repository still reads Relation values from normalized edges.
- One combined fixture exercises Formula backfill and row edits, Viewer CSV and label access, independent workflow grants, a retried Connected project write, both standalone restores and target deletion after unlink.
- The benchmark compares equivalent stored numeric and Formula query shapes. Timings vary on the local host and describe samples of 60 Relation reads and 20 repetitions of other reads. Staging should repeat the measurements with representative data and concurrency.
- The EN and VI guides distinguish authoring, independent link permissions, explicit snapshots, upgrade and preview rollback.

## Review Decision

The owner approved merging PR #441 into develop on 2026-11-29. Final-head CI gates integration. Deployment and the default flags remain a separate rollout decision.
