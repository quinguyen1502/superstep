# Review

## Metadata

- Project: superstep
- Review ID: REV-0382
- Task ID: TASK-0393
- Reviewer: Codex Review Agent
- Created: 2026-12-08
- Updated: 2026-12-08
- Outcome: approved for QA

## Review Scope

- Version parity across all synchronized `0.15.0` artifacts:
  - `backend/pyproject.toml` (`0.14.0 -> 0.15.0`)
  - `frontend/package.json` (`0.14.0 -> 0.15.0`, `@superstep/react`: `0.1.5 -> 0.1.6`)
  - `packages/react/package.json` (`0.1.5 -> 0.1.6`, peer `@superstep/sdk`: `^0.2.0 || ^0.3.0 || ^0.4.0 || ^0.5.0`)
  - `sdk/typescript/package.json`, `sdk/typescript/src/client.ts`, `sdk/typescript/scripts/smoke-package.mjs` (`0.4.0 -> 0.5.0`)
  - `sdk/python/src/superstep/_version.py`, `sdk/python/tests/test_release.py`, `scripts/install.sh` (`0.14.0 -> 0.15.0`)
  - `package-lock.json`: updated strictly the workspace entries for `frontend`, `packages/react`, and `sdk/typescript` without unrelated dependency churn.
- `CHANGELOG.md`: promoted `## Unreleased` changes to `## 0.15.0 (release candidate)`, added the modular codebase decomposition summary (`DatasetGrid`, `RunService`, core backend/CLI modules, export engine modules under 600 lines), documented TypeScript SDK `0.5.0` and React toolkit `0.1.6` compatibility, and documented migrations `0075–0078`.

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0393-release-0-15-0.md`
- `.factory-state/tasks/done/TASK-0373-release-0-14-0.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- Release candidate remains marked `(release candidate)` on `develop`; final release date, `main` promotion, immutable tags (`v0.15.0`, `sdk-ts-v0.5.0`, `sdk-react-v0.1.6`), and package/image publication stay separate owner-approved steps.

## Validation Review

- Reviewed passing workspace build, lint, frontend Vitest (`45 files / 199 tests`), `@superstep/react` Vitest (`3 files / 22 tests`), `@superstep/sdk` Vitest (`9 files / 118 tests`), `@superstep/sdk` `gen:check` / `typecheck` / `test:package`, `npm pack --dry-run` (`@superstep/sdk@0.5.0` 88 files, `@superstep/react@0.1.6` 104 files), Python SDK/CLI/installer pytest (`38 passed`), backend `test_layers.py` + `test_api_envelope.py` (`8 passed`), `test_health_version.py` (`1 passed`), disposable SQLite Alembic upgrade (`0074_dataset_shares -> 0078_storage_workflow_grants`), `bash -n scripts/install.sh`, unused release tags, `factory validate --only hygiene`, and `factory ids check --ref origin/develop`.

## Assumptions

- Target integration branch is `develop`; `@superstep/react-native` keeps its independent release cycle.

## Required Follow-Up

- Wait for full GitHub Actions CI matrix (including Postgres 17 + Redis 7 and Playwright E2E shards) on the Ready PR before owner merge approval.
