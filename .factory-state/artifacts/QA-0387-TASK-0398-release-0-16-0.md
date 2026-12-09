# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0387
- Task ID: TASK-0398
- QA Owner: Antigravity QA
- Created: 2026-12-09
- Updated: 2026-12-09
- Outcome: passed to done

## Validation Scope

Synchronized `0.16.0` version alignment across server, frontend, Python SDK, CLI, and installer; workspace build/lint/test parity; Python CLI MCP bridge tests; disposable SQLite Alembic upgrade from `0078` to `0079`; Factory hygiene and ID uniqueness checks; and release tag availability for the Superstep `0.16.0` release candidate.

## Acceptance Criteria Coverage

- Criterion: Server, frontend, Python SDK, CLI, and installer align on `0.16.0`, with zero unintended `0.15.0` version pins remaining.
  - Result: Pass
  - Evidence: `cd sdk/python && .venv/bin/pytest tests/test_release.py tests/test_cli.py -q` passed (`24 passed`), `PYTHONPATH=src ../../backend/.venv/bin/pytest tests/test_cli_mcp.py -q` passed (`9 passed`), `bash -n scripts/install.sh` exited `0`, and `git grep -n "0\.15\.0" -- ':!.factory-state/' ':!CHANGELOG.md'` returned zero matches.
- Criterion: Workspace packages (`@superstep/sdk` `0.5.0`, `@superstep/react` `0.1.6`, `frontend` `0.16.0`) build, lint, and pass all unit tests.
  - Result: Pass
  - Evidence: `npm run build && npm run lint && npm test` exited `0` (`frontend`: `45 files / 201 tests`; `@superstep/react`: `3 files / 22 tests`; `@superstep/sdk`: `9 files / 118 tests`).
- Criterion: Migration `0079_mcp_oauth` upgrades cleanly from `0078_storage_workflow_grants` and is idempotent; candidate tag `v0.16.0` is unused; Factory hygiene passes.
  - Result: Pass
  - Evidence: Disposable SQLite Alembic run upgraded `0078_storage_workflow_grants -> 0079_mcp_oauth (head)` and re-ran `alembic upgrade head` idempotently. `git tag -l 'v0.16.0'` returned empty. `factory validate --only hygiene` and `factory ids check --ref origin/develop` exited `0`.

## Checks Performed

- `git tag -l 'v0.16.0'` -> empty (unused, exit `0`)
- `git grep -n "0\.15\.0" -- ':!.factory-state/' ':!CHANGELOG.md'` -> no matches
- `bash -n scripts/install.sh` -> exit `0`
- `cd sdk/python && .venv/bin/pytest tests/test_release.py tests/test_cli.py -q` -> **24 passed** (4.14s, exit `0`)
- `cd sdk/python && PYTHONPATH=src ../../backend/.venv/bin/pytest tests/test_cli_mcp.py -q` -> **9 passed** (1.32s, exit `0`; ran unsandboxed for local stdio-to-HTTP MCP socket binding)
- `npm run build && npm run lint && npm test` -> exit `0` (`frontend`: `45 files / 201 tests`; `@superstep/react`: `3 files / 22 tests`; `@superstep/sdk`: `9 files / 118 tests`)
- Disposable SQLite Alembic upgrade check (`0078_storage_workflow_grants -> 0079_mcp_oauth (head)` + second `alembic upgrade head`) -> exit `0`
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py -q` -> **8 passed** (4.77s, exit `0`)
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit `0`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit `0`
- GitHub Actions CI on Draft PR #461 -> **24 successful, 0 failing, 0 cancelled, 1 skipped** (expected `Image/Publish to GHCR` PR skip), covering Backend SQLite, Backend Postgres 17 + Redis 7, 3 Playwright E2E shards, Chat host E2E, React Native, Docker Compose, Image smoke, Python/TS SDKs, CLI, and Factory verification.

## Gaps Or Untested Areas

- Full GitHub Actions CI matrix (including Backend SQLite, Backend Postgres 17 + Redis 7, and Playwright E2E shards) runs on the Draft PR.
- Promotion to `main`, replacing `(release candidate)` with the release date in `CHANGELOG.md`, pushing immutable tag `v0.16.0`, and PyPI/GHCR/GitHub Release publication await explicit owner approval.

## Residual Risk

- Low risk; all workspace builds, release parity tests, migration upgrade paths, and Factory checks passed locally.

## Assumptions

- Target integration branch is `develop`; `@superstep/sdk` (`0.5.0`) and `@superstep/react` (`0.1.6`) stay unchanged since no files changed in either package after `v0.15.0`.
