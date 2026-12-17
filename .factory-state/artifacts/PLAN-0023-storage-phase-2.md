# Storage Phase 2 Delivery Plan

## Metadata

- Project: superstep
- Plan ID: PLAN-0023
- Status: Completed — Accepted REQ-0106; Milestones 1A–1D (TASK-0402 to TASK-0405) done (released in 0.17.0).
- Owner: Thái Quí Nguyễn
- Baseline: origin/develop at 1f1dafaf
- Related Requirements: REQ-0106

## Objective

Deliver Storage Phase 2 in four independent, verifiable PR milestones (`1A` -> `1D`), each with full backend/frontend tests, review, QA, and owner approval before merge.

## Work Breakdown

| Milestone | Scope | Status |
|---|---|---|
| Milestone 1A (`TASK-0402`) | Grant permissions (`read`/`write`/`read_write`), `storage` canvas node (`read_file`/`write_file`/`list_files`), `storage` Agent tools, `.md`/`.json` text support | Done |
| Milestone 1B (`TASK-0403`) | Public Storage share links (`storage_shares` migration, `/storage-view#<token>` + `/api/public/v1/storage-view` via `X-Storage-Share`, Studio Share panel & dialogs) | Done |
| Milestone 1C (`TASK-0404`) | Studio MCP Storage authoring tools (`studio_list_storage_collections`, `studio_list_storage_files`, `studio_read_storage_file`, `studio_create_storage_collection`, `studio_upload_storage_text_file`, `studio_grant_storage_workflow`) | Done |
| Milestone 1D (`TASK-0405`) | Scoped `storage_api_tokens`, `/api/v1/storage/...`, Python & TypeScript `StorageClient` SDKs, Studio token UI, EN/VI handbook & acceptance | Done |

## Sequence & Gates

1. Execute Milestone 1A (`TASK-0402`), validate backend/frontend/E2E suites + CI, and obtain owner merge approval before starting Milestone 1B.
2. Each milestone must preserve DEC-0009 layering, DEC-0008 shadcn/theme-token UI conventions, DEC-0025 confirmation dialogs, and EN/VI locale parity.
