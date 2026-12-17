# Storage MVP delivery plan

## Metadata

- Project: superstep
- Plan ID: PLAN-0022
- Status: Completed — TASK-0382 to TASK-0385 done (released in 0.15.0).
- Owner: project owner
- Baseline: develop at 3b60b92b
- Related Requirements: REQ-0105
- Related Design: DES-0010
- Related Architecture: ARCH-0006

## Objective

Complete the private upload, picker and workflow read loop. Deliver one verifiable PR per task with review and QA.

## Context Reviewed

- [Requirement](REQ-0105-storage-mvp.md), [design](DES-0010-storage-mvp.md), and [architecture](ARCH-0006-storage-mvp.md).
- [Existing attachment storage](REQ-0080-attachment-storage.md) and [storage decision](../decisions/DEC-0074-attachment-storage.md).
- Dataset ownership and workflow grants provide a permission precedent. Existing model attachment handling provides a transient content precedent.

## Work Breakdown

| Task | Deliverable | Depends on |
| --- | --- | --- |
| [TASK-0382](../tasks/done/TASK-0382-storage-foundation.md) | Private Storage collections and file API | Accepted MVP scope |
| [TASK-0383](../tasks/done/TASK-0383-storage-studio.md) | Storage library in Studio | TASK-0382 |
| [TASK-0384](../tasks/done/TASK-0384-storage-workflow-read.md) | Read Storage files in workflows | TASK-0383 |
| [TASK-0385](../tasks/done/TASK-0385-storage-mvp-acceptance.md) | Accept the Storage MVP | TASK-0384 |

## Sequence

1. Finalize the provider-neutral file contract, authorization checks and durable upload behavior with the foundation.
2. Add the user-facing library and connect the workflow reader to its authorized picker and the trusted read port.
3. Exercise the entire flow and operator recovery before proposing wider enablement.

## Risks And Checks

- Byte-store and database changes cannot share a transaction. Prove pending publication and reconciliation against interrupted operations.
- An auth check at build time does not remain valid for a later run. Verify grant and actor access at execution and preserve public-trigger isolation.
- Watch bounded reads and model context. Verify that content reaches the consumer without entering workflow checkpoints or traces.
- Verify recovery of metadata and file contents together, including storage using a shared S3-compatible backend.

## Approval And Completion

- The owner confirmed the MVP direction. The task breakdown and technical details are proposals for implementation review.
- Each task gets its own branch and approval before merge.
- Completion requires acceptance of all requirement criteria. File writes, public links and external SDKs are follow-up candidates.
