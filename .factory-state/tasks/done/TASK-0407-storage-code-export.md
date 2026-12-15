# Task

## Metadata

- Project: superstep
- Task ID: TASK-0407
- Title: Support Python and TypeScript code export for Private Storage nodes, Agent tools, and LLM attachments
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Requirement IDs: REQ-0106
- Priority: P1
- Size: L

## Objective

Enable Python (LangGraph) and TypeScript (LangGraph.js) single-file and project zip exports for workflows using Private Storage (`storage` canvas nodes, `agent` Storage tools, and `llm` `storage_file` bindings) via Superstep's Public v1 Storage API and scoped `sttok_` tokens, while ensuring raw Studio collection/file IDs and secrets never appear in exported files.

## Acceptance Criteria

- Workflows using `storage` nodes (`read_file`, `write_file`, `list_files`), `agent` tools (`source: "storage"`), and `llm` `storage_file` bindings export cleanly via `/api/workflows/{wid}/export/python`, `/api/workflows/{wid}/export/typescript`, and their `/project` zip endpoints without raising `STORAGE_EXPORT_UNAVAILABLE`.
- Internal collection/file IDs are mapped via `_storage_collection` / `_storage_file` to ordered environment variables (`SUPERSTEP_URL`, `STORAGE_COLLECTION_<n>_ID`, `STORAGE_COLLECTION_<n>_TOKEN`, `STORAGE_FILE_<m>_ID`); raw Studio IDs and secrets never appear in exported code or zip files.
- Generated Python (`PY_STORAGE`) and TypeScript (`TS_STORAGE`) runtimes support offline mock mode (when collection env vars and `LLM_PROVIDER` are unset), explicit errors in live mode or when static `STORAGE_FILE_<m>_ID` is missing while collection env vars are configured, bounded UTF-8 reads (`STUDIO_STORAGE_READ_MAX_KB`), 1 MiB bounded writes with deterministic `Idempotency-Key`, and strict extension/MIME validation.
- Agent Storage tool `content` payloads are redacted from `steps` in exported Agent executions.
- Non-Storage workflow exports stay byte-for-byte unchanged so existing Python/TypeScript/project snapshot tests pass.
- Dead `STORAGE_EXPORT_UNAVAILABLE` error code is removed cleanly from `core/errors.py`, `docs/api-errors.md`, `frontend/src/locales/en.json`, and `frontend/src/locales/vi.json`.
- Unit/integration tests (`test_export_storage_adapter.py`), updated storage tests, EN/VI handbook guides, `CHANGELOG.md`, `REV-0396`, and `QA-0396` pass and pass CI cleanly.

## Validation Plan

- `backend/.venv/bin/python -m pytest backend/tests/test_export_storage_adapter.py backend/tests/test_python_export.py backend/tests/test_typescript_export.py backend/tests/test_project_export.py backend/tests/test_export_retriever_adapter.py backend/tests/test_storage_workflow_read.py backend/tests/test_storage_workflow_write.py backend/tests/test_storage_acceptance.py backend/tests/test_api_envelope.py backend/tests/test_layers.py`
- `npm run build && npm run lint && npm test`
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python3 check_images.py site`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/artifacts/REV-0396-storage-code-export.md`
- `.factory-state/artifacts/QA-0396-storage-code-export.md`

## Activity Log

- 2026-12-15: Created `TASK-0407` on branch `factory/task-0407-storage-code-export`.
- 2026-12-15: Implemented Storage export metadata, `storage_export.py` (`PY_STORAGE`/`TS_STORAGE`), Python & TypeScript node/LLM/Agent exporter hooks, project zip `.env.example` + README updates, `STORAGE_EXPORT_UNAVAILABLE` cleanup, `test_export_storage_adapter.py`, updated tests/docs/handbook, and passed backend pytest (`97 passed, 49 skipped`), `npm run build && npm run lint && npm test`, Zensical EN/VI builds, `REV-0396`, and `QA-0396`; moved `TASK-0407` to `qa`.
- 2026-12-15: Owner approved PR #473 merge after 25/25 CI checks passed; moved `TASK-0407` to `done`.
