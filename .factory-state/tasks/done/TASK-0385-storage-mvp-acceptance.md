# Accept the Storage MVP

## Metadata

- Project: superstep
- Task ID: TASK-0385
- Status: done
- Owner: project owner
- Requirement IDs: REQ-0105
- Design IDs: DES-0010
- Architecture IDs: ARCH-0006

## Objective

Verify the private Storage workflow end to end and document operational recovery.

## Scope

- In scope: Acceptance of the library, model consumer, authorization, supported backends, backup/restore and rollout. Update English and Vietnamese handbook pages.
- Out of scope: Default enablement or rollout to live environments without owner direction.

## Inputs And Related Artifacts

- [Requirement](../../artifacts/REQ-0105-storage-mvp.md)
- [Design](../../artifacts/DES-0010-storage-mvp.md)
- [Architecture](../../artifacts/ARCH-0006-storage-mvp.md)
- [Plan](../../artifacts/PLAN-0022-storage-mvp.md)
- [Attachment storage decision](../../decisions/DEC-0074-attachment-storage.md)
- [Review REV-0374](../../artifacts/REV-0374-TASK-0385-storage-mvp-acceptance.md)
- [QA report QA-0374](../../artifacts/QA-0374-TASK-0385-storage-mvp-acceptance.md)

## Expected Outputs And Implementation Notes

Use representative file collections and disposable deployments. Preserve the existing attachment lifecycle and check upgrades and disablement.

## Dependencies

- [TASK-0384](../done/TASK-0384-storage-workflow-read.md)

## Acceptance Criteria

- Upload a file, reuse it in two workflows, check outputs, deny access after revocation, then recover metadata and bytes and run again. Record UI evidence and the exact supported execution scope.

## Validation Plan

- Playwright and backend integration on SQLite and PostgreSQL. Restore a disposable filesystem deployment and a separate S3-compatible test deployment. Run strict EN/VI handbook builds.

## Progress And Outcome

- Completed end-to-end Storage MVP acceptance across SQLite, PostgreSQL 17, filesystem (`fs`), and MinIO (`s3`) deployments (`backend/tests/test_storage_acceptance.py` and live `pg_dump`/`psql` + `uvicorn` recovery rehearsals), extended Playwright E2E coverage (`frontend/e2e/storage-workflow.spec.ts`), updated `docker-compose.yml` and deploy guides (`docs/storage-library.md`, `docs/deploy/env-vars*.md`), and added bilingual handbook pages and screenshots (`handbook/docs/{en,vi}/guide/storage.md`).
- Recorded [REV-0374](../../artifacts/REV-0374-TASK-0385-storage-mvp-acceptance.md) (approved for QA, no blocking findings) and [QA-0374](../../artifacts/QA-0374-TASK-0385-storage-mvp-acceptance.md) (passed; 57/57 backend tests, 4/4 Playwright tests on SQLite and 4/4 on PostgreSQL, strict EN/VI Zensical builds passing).
- `STUDIO_ENABLE_STORAGE` remains `0` by default pending explicit owner direction.
- Owner approved PR #446 on 2026-12-02 after all 25 CI checks passed on `61410219` (0 failing, 2 skipped); moved TASK-0385 to `done` on the same single-commit PR before Ready-for-review promotion.
