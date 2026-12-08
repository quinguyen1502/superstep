# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0382
- Task ID: TASK-0393
- QA Owner: Codex QA Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: passed to done

## Validation Scope

Synchronized version parity, TypeScript SDK & React toolkit build/lint/test/pack checks, OpenAPI/socket schema parity, Python SDK & installer checks, disposable SQLite Alembic migration verification (`0074 -> 0078`), Factory hygiene, and tag availability for the Superstep `0.15.0` release candidate.

## Acceptance Criteria Coverage

- Criterion: Server, frontend, Python SDK, CLI, and installer align on `0.15.0`.
  - Result: Pass
  - Evidence: `sdk/python/.venv/bin/pytest tests/test_release.py tests/test_cli.py tests/test_dataset.py` passed (`38 passed`), including `test_cli_server_and_installer_share_one_version` and installer mock `uv` runs. `bash -n scripts/install.sh` exited 0.
- Criterion: TypeScript SDK `0.5.0` and React toolkit `0.1.6` agree with the workspace lockfile and pass build, schema check, typecheck, smoke, and pack dry-runs.
  - Result: Pass
  - Evidence: `npm run build && npm run lint && npm test` passed (`frontend`: `45 files / 199 tests`; `@superstep/react`: `3 files / 22 tests`; `@superstep/sdk`: `9 files / 118 tests`). `npm run gen:check --workspace=@superstep/sdk`, `typecheck`, and `test:package` passed. `npm pack --dry-run` verified `superstep-sdk-0.5.0.tgz` (88 files) and `superstep-react-0.1.6.tgz` (104 files).
- Criterion: Migrations `0075–0078` apply cleanly from `0074` and are idempotent; candidate tags are unused; Factory hygiene passes.
  - Result: Pass
  - Evidence: Disposable SQLite Alembic run upgraded `0074_dataset_shares -> 0078_storage_workflow_grants` and re-ran `Database.migrate()` idempotently. `git tag -l 'v0.15.0' 'sdk-ts-v0.5.0' 'sdk-react-v0.1.6'` returned empty. `factory validate --only hygiene` and `factory ids check --ref origin/develop` exited 0.

## Checks Performed

- `git tag -l 'v0.15.0' 'sdk-ts-v0.5.0' 'sdk-react-v0.1.6'` -> empty (all unused, exit 0)
- `bash -n scripts/install.sh` -> exit 0
- `cd sdk/python && .venv/bin/pytest tests/test_release.py tests/test_cli.py tests/test_dataset.py` -> **38 passed** (4.16s, exit 0)
- `npm run build && npm run lint && npm test` -> exit 0 (`frontend`: `45 files / 199 tests`; `@superstep/react`: `3 files / 22 tests`; `@superstep/sdk`: `9 files / 118 tests`)
- `npm run gen:check --workspace=@superstep/sdk && npm run typecheck --workspace=@superstep/sdk && npm run test:package --workspace=@superstep/sdk` -> exit 0
- `npm pack --dry-run --cache /tmp/npm-cache --workspace=@superstep/sdk && npm pack --dry-run --cache /tmp/npm-cache --workspace=@superstep/react` -> `superstep-sdk-0.5.0.tgz` (88 files), `superstep-react-0.1.6.tgz` (104 files), exit 0
- Disposable SQLite Alembic upgrade check (`0074_dataset_shares -> 0078_storage_workflow_grants` + second `Database.migrate()`) -> exit 0
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py` -> **8 passed** (5.12s, exit 0)
- `cd backend && .venv/bin/python -m pytest tests/test_health_version.py` -> **1 passed** (2.70s, exit 0)
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit 0

## Gaps Or Untested Areas

- Full backend/Postgres 17 + Redis 7 matrix and Playwright E2E shards run on the Ready PR via GitHub Actions CI.
- Promotion to `main`, release date replacement in `CHANGELOG.md`, immutable tag pushes, and PyPI/npm/GHCR publication stay outside this preparation PR and await explicit owner approval.

## Residual Risk

- Low risk; all workspace package versions, schemas, and migrations validated cleanly locally.

## Assumptions

- Target integration branch is `develop`.
