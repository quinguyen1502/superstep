# Storage Phase 2

## Metadata

- Project: superstep
- Requirement ID: REQ-0106
- Status: Implemented
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Source: Owner approved the four-milestone Storage Phase 2 plan (Workflow Storage read/write node and Agent tools, Public Share Links, Studio MCP Storage tools, Public Storage API and SDKs).

## Objective

Extend private Storage from a read-only LLM attachment source into a full read/write workflow primitive, shareable read-only link destination, Studio MCP authoring resource, and public v1 API with Python/TypeScript SDK clients.

## Scope

1. **Milestone 1A — Workflow Storage Read/Write Node & Agent Tools (`TASK-0402`)**:
   - Upgrade `storage_workflow_grants` with `read`, `write`, and `read_write` permissions.
   - Add a dedicated `storage` canvas node (`read_file`, `write_file`, `list_files`) and `storage` Agent tools (`list_files`, `read_file`, `write_file`).
   - Support bounded UTF-8 text reads and writes for `.txt`, `.csv`, `.md`, and `.json` with deterministic idempotency keys on retries, `dry_run` isolation, safe trace/checkpoint metadata, and `RESOURCES_MANAGE` + grant enforcement.
2. **Milestone 1B — Public Share Links (`StorageShare`)**:
   - Optional token-based read-only public sharing for a single Storage file or collection (`/s/{token}` and `/api/public/storage/{token}`), hashed token storage, rotation/revocation, optional expiration, IP rate limits, and attachment-forced XSS-safe headers.
3. **Milestone 1C — Studio MCP Storage Tools (`/mcp/studio`)**:
   - Add non-destructive Studio MCP tools for listing collections, listing/reading files, creating collections, uploading bounded UTF-8 text files, and managing workflow storage grants.
4. **Milestone 1D — Public Storage API v1 & SDKs**:
   - Scoped `storage_api_tokens` (`sttok_`), `/api/v1/storage/...` OpenAPI-typed routes, `StorageClient`/`AsyncStorageClient` in Python SDK, `StorageClient` in TypeScript SDK, and EN/VI handbook updates.

## Acceptance Criteria

- Workflow grant permissions (`read`, `write`, `read_write`) enforce runtime access checks and save-time authoring checks without leaking unauthorized collection/file metadata.
- `storage` canvas nodes and `storage` Agent tools read, list, and write `.txt`/`.csv`/`.md`/`.json` files cleanly, preserve retry idempotency, omit raw bytes/content from checkpoints and traces, and leave public/demo triggers disabled.
- Public share links, Studio MCP Storage tools, and Public v1 API/SDKs follow Superstep layering (`docs/backend-architecture.md`), error envelopes (`docs/api-errors.md`), and UI conventions (`docs/ui-conventions.md`).
- Schema changes use additive SQLite/PostgreSQL Alembic migrations and verified local + CI test suites.

## Related Artifacts

- `.factory-state/artifacts/REQ-0105-storage-mvp.md`
- `.factory-state/artifacts/ARCH-0006-storage-mvp.md`
- `.factory-state/artifacts/PLAN-0022-storage-mvp.md`
- `.factory-state/artifacts/PLAN-0023-storage-phase-2.md`
