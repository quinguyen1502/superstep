# Accept the Storage MVP

## Metadata

- Project: superstep
- Task ID: TASK-0385
- Status: todo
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

## Expected Outputs And Implementation Notes

Use representative file collections and disposable deployments. Preserve the existing attachment lifecycle and check upgrades and disablement.

## Dependencies

- [TASK-0384](../done/TASK-0384-storage-workflow-read.md)

## Acceptance Criteria

- Upload a file, reuse it in two workflows, check outputs, deny access after revocation, then recover metadata and bytes and run again. Record UI evidence and the exact supported execution scope.

## Validation Plan

- Playwright and backend integration on SQLite and PostgreSQL. Restore a disposable filesystem deployment and a separate S3-compatible test deployment. Run strict EN/VI handbook builds.
