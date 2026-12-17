# Task

## Metadata

- Project: superstep
- Task ID: TASK-0413
- Title: Sync roadmap, project notes, and completed requirement/plan statuses
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-17
- Updated: 2026-12-17
- Requirement IDs: None (Factory housekeeping)
- Depends On: TASK-0412
- Priority: P2
- Size: S

## Objective

Reconcile stale Factory metadata across `.factory-state/artifacts/REQ-*.md`, `.factory-state/artifacts/PLAN-*.md`, `roadmap.md`, and outdated CI notes in `project.md` so delivery records accurately reflect the completed and released state at Superstep `v0.18.0`.

## Acceptance Criteria

- All stale `REQ-*.md` files whose work is completed (`TASK-*` in `.factory-state/tasks/done/`, or explicitly deferred/declined by the owner) have `- Status:` starting with `Implemented`, preserving historical approval dates and deferred-scope notes.
- All `PLAN-*.md` files (`PLAN-0001` through `PLAN-0023`) have `- Status:` starting with `Completed`, preserving historical approvals and deferred tables.
- `roadmap.md` corrects outdated historical statuses (`TASK-0086`, `TASK-0172`, `REQ-0077`, `REQ-0078`, `REQ-0082`, `REQ-0086`, `REQ-0089`, `REQ-0090`, and `0.11.0`–`0.12.0` publication notes) and appends factual sections covering `TASK-0281` through `TASK-0412` and releases `0.13.0` through `0.18.0`.
- `project.md` updates outdated CI notes ("e2e is not on CI" and "GitHub Actions does not run while the account's billing blocks it") to reflect current GitHub Actions coverage.
- `factory validate --only hygiene` and `factory ids check --ref origin/develop` pass with zero errors, and no product source files or `CHANGELOG.md` are modified.

## Validation Plan

- Verify via script that zero `REQ-*.md` and zero `PLAN-*.md` files have stale non-completed status lines.
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `roadmap.md`
- `project.md`
- `.factory-state/artifacts/REV-0402-sync-roadmap-and-artifacts.md`
- `.factory-state/artifacts/QA-0402-sync-roadmap-and-artifacts.md`

## Activity Log

- 2026-12-17: Created `TASK-0413` on branch `factory/task-0413-sync-roadmap-and-artifacts` from `origin/develop`.
- 2026-12-17: Updated 24 stale `REQ-*` statuses, 22 `PLAN-*` statuses, `roadmap.md`, and `project.md`; verified `bad_reqs: 0`, `bad_plans: 0`, `factory validate --only hygiene`, and `factory ids check --ref origin/develop`; completed `REV-0402` and `QA-0402`; moved `TASK-0413` to `review`.
- 2026-12-17: Owner approved PR #481 merge after 24/24 CI checks passed; moved `TASK-0413` to `done` on PR #481.
