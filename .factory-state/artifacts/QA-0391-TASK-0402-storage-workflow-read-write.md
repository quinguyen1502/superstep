# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0391
- Task ID: TASK-0402
- QA Owner: AI Software Factory (advisory; awaiting owner merge review)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: pass

## Validation Scope

Milestone 1A (`TASK-0402`) on `factory/task-0402-storage-workflow-read-write` against `origin/develop` (`1f1dafaf`): Storage grant permission levels (`read`, `write`, `read_write`), `storage` canvas node (`read_file`, `write_file`, `list_files`), `storage` Agent tools, `.md`/`.json` support, trace privacy, and E2E Studio integration.

## Acceptance Criteria Coverage

- Criterion: Alembic migration `0080_storage_grant_permissions` upgrades/downgrades cleanly and existing grants default to `read`.
  - Result: pass
  - Evidence: `test_grant_permissions_migration_and_matrix` verified `0080` column/constraint creation, non-read downgrade guard, downgrade to `0079`, and re-upgrade to head.
- Criterion: Grant permissions (`read`, `write`, `read_write`) and `RESOURCES_MANAGE` are enforced at save-time and run-time; demo/public triggers stay blocked.
  - Result: pass
  - Evidence: `test_storage_workflow_write.py` verified full read/write/read_write matrix, `PERMISSION_DENIED` on viewer save, `STORAGE_GRANT_DENIED` on runtime write without `RESOURCES_MANAGE` or grant, and `STORAGE_TRIGGER_UNAVAILABLE` in demo mode.
- Criterion: `write_file` validates `.txt`/`.csv`/`.md`/`.json` UTF-8 content, respects `dry_run`, and deduplicates retries via `operation_id`.
  - Result: pass
  - Evidence: Verified `.md` live write + download, `.json` structured write, `dry_run` returning simulated metadata with zero DB/store mutation, `STORAGE_FILE_UNSUPPORTED` on `.exe`, and deterministic idempotency returning the exact `file_id` on retry.
- Criterion: `storage` canvas node and `storage` Agent tool execute cleanly, keep write content out of trace events, and block code export with `STORAGE_EXPORT_UNAVAILABLE`.
  - Result: pass
  - Evidence: `test_agent_storage_tools_trace_redaction_and_metadata` executed multi-turn Agent `write_file` + `read_file`, confirmed secret `content` absence from persisted `Run.events`, checked subgraph scope stripping, validator/template sanitization, and `/export/{python,typescript}` refusal.
- Criterion: Frontend builds, passes strict UI lint, passes EN/VI parity, and passes Playwright E2E for granting `read_write` access and executing a `Storage` `write_file` node.
  - Result: pass
  - Evidence: `npm run build && npm run lint && npm test` passed (`45/201` frontend, `3/22` react, `9/118` ts-sdk); Playwright `e2e/storage-workflow.spec.ts` + `e2e/storage.spec.ts` passed `5/5` tests after final fix.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| Backend Storage & architecture (`tests/test_layers.py`, `test_api_envelope.py`, `test_storage_library.py`, `test_storage_workflow_read.py`, `test_storage_workflow_write.py`, `test_storage_acceptance.py`) | Passed | 24 passed, 20 skipped (external MinIO S3 & Postgres fixtures skipped without external env) |
| Backend Agent suite (`tests/test_agent_node.py`) | Passed | 21 passed (unsandboxed for local `127.0.0.1` HTTP tool fixture) |
| `npm run build && npm run lint && npm test` | Passed | Build (`@superstep/sdk`, `@superstep/react`, `frontend` + widget) + `oxlint` + `check-ui-classes.mjs --strict` + Vitest (`45/201` frontend, `3/22` react, `9/118` sdk) |
| Playwright E2E (`e2e/storage-workflow.spec.ts`, `e2e/storage.spec.ts`) | Passed | 5 passed in 50.4s (including `read_write` grant UI + `Storage` `write_file` node workflow run) |
| `factory validate --only hygiene` | Passed | Executed post-artifact creation |
| `factory ids check --ref origin/develop` | Passed | Executed post-artifact creation |

## Gaps And Residual Risk

- External Postgres and MinIO S3 Storage acceptance variants (`20` skipped locally) remain gated by GitHub Actions CI (`CI/Backend (pytest on Postgres)` and `CI/Attachment storage on MinIO`).
- Full repo backend test suite outside the targeted Storage/Agent/Architecture modules will run on GitHub Actions CI for this PR.

## QA Decision

pass
