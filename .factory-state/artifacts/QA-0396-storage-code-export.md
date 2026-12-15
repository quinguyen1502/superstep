# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0396
- Task ID: TASK-0407
- QA Owner: AI Software Factory & Thái Quí Nguyễn (owner approved merge)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: pass

## Validation Scope

`TASK-0407` on `factory/task-0407-storage-code-export` against `origin/develop` (`9c2bec5e`): Python (LangGraph) and TypeScript (LangGraph.js) single-file and project zip code export support for Private Storage (`storage` nodes, `llm` `storage_file` attachments, and `agent` Storage tools).

## Acceptance Criteria Coverage

- Criterion: Workflows with `storage` nodes, `llm` `storage_file`, and `agent` Storage tools export cleanly without `STORAGE_EXPORT_UNAVAILABLE` and never leak Studio IDs or secrets.
  - Result: pass
  - Evidence: `test_storage_workflow_read.py`, `test_storage_workflow_write.py`, `test_storage_acceptance.py`, and `test_export_storage_adapter.py::test_no_raw_ids_and_project_zip` passed cleanly.
- Criterion: Generated Python and TypeScript runtimes execute `list_files`, `read_file`, `write_file`, LLM attachments, Agent tool calls (with `content` redacted in `steps`), offline mock mode, live missing-var errors, and server error propagation cleanly.
  - Result: pass
  - Evidence: `test_export_storage_adapter.py` executed generated Python workflows against the mock Public v1 API server (`test_storage_node_list_read_and_write`, `test_llm_storage_attachment_and_fallback`, `test_agent_storage_tools_and_step_redaction`, `test_offline_mock_and_error_guards`) and verified strict TypeScript typing with `tsc --noEmit` (`test_typescript_storage_exports_typecheck_with_tsc`). Local host lacks `deno` binary (`3` Deno execution subtests skipped locally; gated by CI Deno job).
- Criterion: Existing export snapshots, API error envelope/locale parity, architecture layers, frontend workspace, EN/VI handbook builds, and Factory hygiene pass cleanly.
  - Result: pass
  - Evidence: `test_python_export.py`, `test_typescript_export.py`, `test_project_export.py`, `test_export_retriever_adapter.py`, `test_api_envelope.py`, `test_layers.py`, `npm run build && npm run lint && npm test`, Zensical EN/VI builds + `check_images.py`, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` all exited `0`.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| Backend export, Storage, envelope & layer pytest (`10` test files) | Passed | `97 passed, 49 skipped` in `88.65s` (unsandboxed for local loopback HTTP server; skips are local absent `deno`, Postgres, and MinIO S3) |
| Frontend build, lint & unit tests (`npm run build && npm run lint && npm test`) | Passed | `@superstep/sdk` (`10` files / `121` tests), `@superstep/react`, `frontend` build, `oxlint`, strict UI class check, and locale parity all exited `0` |
| Handbook Zensical EN & VI builds + `check_images.py site` | Passed | EN `2.94s` (`No issues found`), VI `2.78s` (`No issues found`), `all images found` |
| `factory validate --only hygiene` & `factory ids check --ref origin/develop` | Passed | Executed post-artifact creation |

## Gaps And Residual Risk

- Deno runtime execution (`deno run` / `deno check`) of exported TypeScript Storage workflows (`3` skipped tests locally) plus Postgres and MinIO S3 suites are gated by GitHub Actions CI on the PR.

## QA Decision

pass
