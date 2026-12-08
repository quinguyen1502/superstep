# Review

## Metadata

- Project: superstep
- Review ID: REV-0387
- Task ID: TASK-0398
- Reviewer: Antigravity Review
- Created: 2026-12-09
- Updated: 2026-12-09
- Outcome: approved for QA

## Review Scope

- Version parity across all synchronized `0.16.0` artifacts:
  - `backend/pyproject.toml` (`0.15.0 -> 0.16.0`)
  - `frontend/package.json` (`0.15.0 -> 0.16.0`)
  - `package-lock.json`: updated strictly the `frontend` workspace entry (`0.15.0 -> 0.16.0`) without unrelated dependency churn.
  - `scripts/install.sh` (`SUPERSTEP_VERSION:-0.15.0 -> 0.16.0`)
  - `sdk/python/src/superstep/_version.py` (`0.15.0 -> 0.16.0`)
  - `sdk/python/tests/test_release.py` (all 4 `0.15.0` assertions updated to `0.16.0`)
- Verified `@superstep/sdk` (`0.5.0`), `@superstep/react` (`0.1.6`), and `@superstep/react-native` have zero source changes between `main` (`v0.15.0`) and `develop` (`277f71be`), so their package versions stay unchanged.
- `CHANGELOG.md`: inserted `## 0.16.0 (release candidate)` summarizing Studio Authoring MCP (`/mcp/studio`) with OAuth 2.1 + PAT, the expanded Workflow Template Library (20 built-ins, filters, badges, sanitize & export parity), mobile Dataset detail screen + default-on `STUDIO_ENABLE_STORAGE=1` (with demo Storage seed), and migration `0079` (`oauth_clients`, `oauth_codes`, `oauth_tokens`). No Factory artifact IDs appear in `CHANGELOG.md`.

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0398-release-0-16-0.md`
- `.factory-state/tasks/done/TASK-0393-release-0-15-0.md`
- `.factory-state/tasks/done/TASK-0395-mobile-dataset-detail-and-demo-storage.md`
- `.factory-state/tasks/done/TASK-0396-workflow-library-upgrade.md`
- `.factory-state/tasks/done/TASK-0397-studio-authoring-mcp-oauth.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- Release candidate remains marked `(release candidate)` on `develop`; final release date (`2026-12-09`), promotion to `main`, immutable tag `v0.16.0`, and PyPI/GHCR/GitHub Release publication remain gated on explicit owner approval.

## Validation Review

- Reviewed passing workspace build, `npm run lint` (`oxlint` + `lint:ui`), `npm test` (`frontend`: `45 files / 201 tests`; `@superstep/react`: `3 files / 22 tests`; `@superstep/sdk`: `9 files / 118 tests`), Python SDK release + CLI tests (`24 passed`) + `test_cli_mcp.py` (`9 passed`), backend `test_layers.py` + `test_api_envelope.py` (`8 passed`), disposable SQLite Alembic upgrade (`0078_storage_workflow_grants -> 0079_mcp_oauth` + idempotent re-run), `bash -n scripts/install.sh`, zero stray `0.15.0` version strings outside docs/records, unused `v0.16.0` tag, `factory validate --only hygiene`, and `factory ids check --ref origin/develop`.

## Assumptions

- Target integration branch is `develop`; `@superstep/sdk` (`0.5.0`), `@superstep/react` (`0.1.6`), and `@superstep/react-native` keep their existing published/independent versions.

## Required Follow-Up

- Verify full GitHub Actions CI checks pass on the Draft PR, then await owner approval before moving `TASK-0398` to `done`, merging to `develop`, promoting to `main`, and tagging `v0.16.0`.
