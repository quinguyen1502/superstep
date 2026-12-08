# Private Storage collections and file API

## Metadata

- Project: superstep
- Task ID: TASK-0382
- Status: done
- Owner: project owner
- Requirement IDs: REQ-0105
- Design IDs: DES-0010
- Architecture IDs: ARCH-0006

## Objective

Establish the separate Storage metadata and byte lifecycle, with personal and team ownership.

## Scope

- In scope: Collections, uploads, authorized download and list/search, usage counters, plain DELETE API semantics, adapter reuse, and additive migrations.
- Out of scope: Public links, workflow integration, and provisioning an operator bucket from the UI.

## Inputs And Related Artifacts

- [Requirement](../../artifacts/REQ-0105-storage-mvp.md)
- [Design](../../artifacts/DES-0010-storage-mvp.md)
- [Architecture](../../artifacts/ARCH-0006-storage-mvp.md)
- [Plan](../../artifacts/PLAN-0022-storage-mvp.md)
- [Attachment storage decision](../../decisions/DEC-0074-attachment-storage.md)

## Expected Outputs And Implementation Notes

Read the architecture and existing attachment store and Dataset access policy. Use isolated namespace, workspace bounds, reversible rollout, and authenticated downloads.

## Dependencies

- Accepted MVP scope; review the proposed design and architecture as part of this task.

## Acceptance Criteria

- An unauthorized actor learns no file metadata. Upload interruption, duplicates, quota failure, and failed store writes keep partial files unavailable. Listing and downloading work against both backends.

## Validation Plan

- Run database migration and API tests on SQLite and PostgreSQL. Test filesystem and MinIO and exercise cross-user/team access, streamed download and deletion/recovery.


## Evidence And Implementation Decisions

- The owner approved merging PR #443 after final CI.
- Owner requested implementation on 2026-11-30. Storage uses an opt-in configuration, scoped filesystem/S3 object keys, and server-checked personal/team access.
- API contract: [Private Storage API](../../../docs/storage-library.md). Default limits are 10 MiB per file, 512 MiB and 1,000 files per collection, configurable by the operator.
- [Review](../../artifacts/REV-0371-TASK-0382-storage-foundation.md) and [QA](../../artifacts/QA-0371-TASK-0382-storage-foundation.md).
