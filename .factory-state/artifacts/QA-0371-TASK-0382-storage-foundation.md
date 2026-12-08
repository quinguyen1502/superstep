# QA for the Storage foundation

## Metadata

- Project: superstep
- QA ID: QA-0371
- Task ID: TASK-0382
- Updated: 2026-11-30
- Outcome: pass for the API preview

## Evidence

- The final Python matrix passed 52 tests against SQLite, temporary PostgreSQL 17, filesystem and a real MinIO instance. It included new API tests and storage, chat file, layer, envelope and existing migration regressions.
- Verified personal and team access, member revocation, opaque cross-collection IDs, safe download headers, unicode search, pagination, and empty-collection deletion.
- Verified chunked upload limits, idempotent retries, concurrent pending reservations, capacity recovery, mismatched checksums, restart cleanup and scoped orphan sweeps. A forced delete failure leaves the object pending cleanup and hides it from lists.
- Verified the Storage downgrade guard and the existing Dataset Formula guard. The opt-in flag is disabled by default and in demo mode.
- All five frontend locale checks passed. Docker Compose config parsed with disposable validation credentials. Factory hygiene and artifact IDs passed.
- The MinIO CI job includes the new Storage API contract tests.

## Gaps and residual risk

- Studio and workflow consumption will be exercised in their own tasks. The operator guide documents backing up both database metadata and file bytes pending the MVP recovery rehearsal.
- Reviewed commit 57144fd0 passed 25 CI checks with two configured skips. The owner approved merge. CI on the final commit gates integration.
