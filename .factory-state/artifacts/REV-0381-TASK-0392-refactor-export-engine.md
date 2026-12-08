# Review

## Metadata

- Project: superstep
- Review ID: REV-0381
- Task ID: TASK-0392
- Reviewer: Codex Review Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: approved for QA

## Review Scope

- Decomposed `backend/app/engine/export_runtime.py` (1,399 -> 10 lines):
  - `backend/app/engine/export_runtime_approval.py` (550 lines): `PY_APPROVAL`, `TS_APPROVAL`
  - `backend/app/engine/export_runtime_managed_py.py` (451 lines): `PY_MANAGED`
  - `backend/app/engine/export_runtime_managed_ts.py` (396 lines): `TS_MANAGED`
- Decomposed `backend/app/engine/browser_export.py` (879 -> 83 lines):
  - `backend/app/engine/browser_export_py_core.py` (339 lines): `PY_RUNTIME_CORE`
  - `backend/app/engine/browser_export_py_live.py` (466 lines): `PY_RUNTIME_LIVE`
- Decomposed `backend/app/engine/browser_export_ts.py` (895 -> 10 lines):
  - `backend/app/engine/browser_export_ts_core.py` (386 lines): `TS_RUNTIME_CORE`
  - `backend/app/engine/browser_export_ts_live.py` (507 lines): `TS_RUNTIME_LIVE`
- Decomposed `backend/app/engine/dataset_python_standalone.py` (803 -> 58 lines):
  - `backend/app/engine/dataset_python_standalone_storage.py` (343 lines): `STANDALONE_STORAGE`
  - `backend/app/engine/dataset_python_standalone_ops.py` (410 lines): `STANDALONE_OPS`
- Decomposed `backend/app/engine/dataset_typescript_standalone.py` (1,405 -> 17 lines):
  - `backend/app/engine/dataset_typescript_standalone_core.py` (483 lines): `STANDALONE_CORE`
  - `backend/app/engine/dataset_typescript_standalone_storage.py` (409 lines): `STANDALONE_STORAGE`
  - `backend/app/engine/dataset_typescript_standalone_ops.py` (507 lines): `STANDALONE_OPS`
- Decomposed `backend/app/engine/python_export.py` (1,761 -> 394 lines):
  - `backend/app/engine/python_export_templates.py` (349 lines): naming tables, literal helpers, `TEMPLATES`, `MODEL`, `FALLBACK`, `FALLBACK_FILES`, `FILES`, `ROUTING`, `DECIDE`
  - `backend/app/engine/python_export_services.py` (294 lines): `HTTP`, `OFFLINE_SERVICE`, `STUBS`, `REDUCER_CODE`
  - `backend/app/engine/python_export_nodes.py` (294 lines): `_PythonNodesMixin` (`slot_tail`, `mcp_call`, `approval_answer`, `node`, `router`, `foreach`, `decision`, `tool`, `email`)
  - `backend/app/engine/python_export_agents.py` (456 lines): `AGENT_FILES`, `HANDOFF`, `AGENT`, `_PythonAgentMixin` (`agent`, `browser_expr`, `dataset_writes`, `agent_calls`)
- Decomposed `backend/app/engine/typescript_export.py` (1,866 -> 401 lines):
  - `backend/app/engine/typescript_export_templates.py` (390 lines): package constants, `KEYWORDS`/`GLOBALS`/`HELPERS`, `split_imports`, `ENV`, `TEMPLATES`, `MODEL`, `FALLBACK`, `FILES`, `FALLBACK_FILES`, `ROUTING`, `DECIDE`
  - `backend/app/engine/typescript_export_services.py` (310 lines): `HTTP`, `NET`, `OFFLINE_SERVICE`, `STUBS`, `REDUCER_CODE`
  - `backend/app/engine/typescript_export_nodes.py` (308 lines): `_TypeScriptNodesMixin` (`ts_slots`, `mcp_call`, `approval_answer`, `node`, `router`, `foreach`, `decision`, `tool`, `email`)
  - `backend/app/engine/typescript_export_agents.py` (485 lines): `AGENT_FILES`, `HANDOFF`, `AGENT`, `_TypeScriptAgentMixin` (`agent`, `browser_expr`, `dataset_writes`, `agent_calls`)
- Removed all seven grandfathered source file exemptions and the grandfathered source comment from `.factory-state/hygiene.yaml`.

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0392-refactor-export-engine.md`
- `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- `.factory-state/standards/architecture.md`
- `.factory-state/standards/coding.md`
- `docs/backend-architecture.md` (`DEC-0009`)
- `.factory-state/hygiene.yaml`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- Local pytest skipped Deno and PostgreSQL parametrized runtime cases (`30`, `41`, and `40` skipped across the core, adapter, and dataset suites) because local `deno` and Postgres are absent; GitHub Actions CI (`Factory verification/verify`, Postgres 17 + Redis 7, and CI jobs with Deno) will exercise the complete matrix on the Ready PR.

## Standards And Architecture Alignment

- **Module size compliance**: All 27 files range between `10` and `550` lines (`9,106` total), strictly under the 600-line ceiling enforced by `.factory-state/hygiene.yaml`, leaving zero grandfathered production source exemptions.
- **Layer boundaries & compatibility**: `tests/test_layers.py` passes cleanly (`engine` imports no upper layer). All existing re-exports (`TEMPLATES`, `MODEL`, `ROUTING`, `DECIDE`, `AGENT`, `split_imports`, `PY_APPROVAL`, `PY_MANAGED`, `TS_APPROVAL`, `TS_MANAGED`, `PY_RUNTIME`, `TS_RUNTIME`, `public_policy`, `with_env`, `export_binding`) are preserved identically.
- **Byte-for-byte parity**: 45/45 SHA-256 digests comparing runtime constants, standalone builders, and exported Python/TypeScript workflows across all 15 built-in templates and `EXAMPLE` matched the pre-refactor baseline with zero mismatches.

## Validation Review

- Verified `wc -l`, 45/45 baseline SHA-256 parity, core export pytest (`122 passed, 30 skipped`), adapter/safeguard pytest (`47 passed, 41 skipped`, unsandboxed with `/usr/local/bin`), browser Python/TypeScript pytest (`29 passed`, unsandboxed with `/usr/local/bin`), dataset standalone/export pytest (`15 passed, 40 skipped`, unsandboxed with `/usr/local/bin`), `factory validate --only hygiene`, and `factory ids check --ref origin/develop`.

## Assumptions

- Target integration branch is `develop`.

## Required Follow-Up

- Monitor full CI matrix (including Deno TypeScript checks and Postgres 17 + Redis 7) on the Ready PR before owner merge approval.
