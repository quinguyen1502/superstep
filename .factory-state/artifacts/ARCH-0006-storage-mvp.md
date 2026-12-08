# Storage MVP architecture

## Metadata

- Project: superstep
- Architecture ID: ARCH-0006
- Status: Proposed
- Owner: project owner
- Related Requirements: REQ-0105

## Architecture

- Use the existing router, service and repository split. Keep collection ownership, file identity, backend locator, size, content type and status in SQLAlchemy models and additive Alembic migrations. Use the personal or team ownership model as a policy reference.
- Reuse filesystem and S3 byte adapters and streaming download conventions where they meet the library contract. Give Storage its own namespace and cleanup rules. Keep chat attachment metadata, keys and retention independent. Use a persistent volume for single-host installs and a shared S3-compatible backend for multi-instance deployments.
- Reserve a stable file ID and track pending uploads. Publish readiness only after bytes are durable and verified. On retries, drops and deletion, reconcile database and byte-store state. Cleanup may delete only Storage-owned keys; cover partial failure and concurrent delete/read. Use an opaque file ID in application APIs and never trust the client to supply a storage key.
- At execution, a server-bound read port checks the current authenticated actor's resource access and the exact saved workflow's collection read grant. Queue workers use trusted run context and resolve the grant again. An input ID is a locator. Define public and other non-interactive triggers as unavailable until an explicit principal policy is designed.
- Reuse the existing transient attachment input pattern for the LLM node as the first supported consumer. The first workflow consumer reads bounded UTF-8 TXT/CSV and builds model input at the call boundary. State and trace store only eligible references and safe metadata. Code sandboxes do not gain direct storage credentials, network access, or mounts.
- Use an additive rollout and verify recovery of both metadata and bytes. A database dump plus a bucket locator is insufficient by itself after the bytes are lost. Exercise backup, restore, and disablement without destroying stored files.

## Rationale And Alternatives

- Separate ownership and retention allow files to outlive chat sessions and be reused. Existing adapters already provide bounded streaming, health probes and provider support. A common adapter may be factored only where required by both call sites.
- Authenticated API downloads allow the app to enforce current grants on each request. Direct-to-bucket transfer or signed links can be considered for larger files after the private access model is tested.
- A bounded reader keeps the runtime contract simpler than a generic file parser or a host filesystem capability. Proposed initial upload cap is 10 MiB, with the workflow consumer constrained by its own read budget and existing model input bounds. Enforce the lower applicable boundary and surface clear errors.

## Verification

- Cross-user and cross-team requests, revoked membership and grants, tampered IDs, deleted and uncommitted files, expired run context, upload retry, and byte-store failures.
- Contract tests on persistent filesystem and MinIO, database migration and rollback tests on SQLite and PostgreSQL, and safe recovery through a new instance.

## Related Artifacts

- [Requirement](REQ-0105-storage-mvp.md)
- [Design](DES-0010-storage-mvp.md)
- [Chat storage decision](../decisions/DEC-0074-attachment-storage.md)
- [Plan](PLAN-0022-storage-mvp.md)
