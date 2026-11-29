# Review the Storage foundation

## Metadata

- Project: superstep
- Review ID: REV-0371
- Task ID: TASK-0382
- Updated: 2026-11-30
- Outcome: owner approved merge after final CI

## Scope and findings

- Inspected the migration, repository transactions, permissions, upload/download API, worker cleanup and operator settings against [the Storage MVP requirement](REQ-0105-storage-mvp.md).
- The review found that the initial library key form could match chat-owned S3 keys when chat scans the bucket root. The final library keys have a distinct suffix. Both sweepers reject objects outside their respective key shapes, and tests verify that a foreign key is retained.
- The backend checks collection visibility before serving metadata or bytes. Privileged team members can mutate files in team collections they can access. Backend locator information and credential errors are excluded from public responses.
- A collection lock serializes idempotency lookup and quota reservation. Files become ready after read-back verification and a fresh access check. Failed publication never deletes any ready file. Removal marks the file inaccessible before retryable byte cleanup.
- The download response is shared with chat attachments and preserves private streaming, content disposition and security headers. The migration is additive and guards downgrades with existing collections.
- No open blocking findings in the foundation. Wider rollout, an end-user Storage screen and a workflow file reader are handled by later tasks in the plan.

## Related Evidence

- [Storage foundation QA](QA-0371-TASK-0382-storage-foundation.md)
- [Storage plan](PLAN-0022-storage-mvp.md)
