# Task

## Metadata

- Project: superstep
- Task ID: TASK-0393
- Title: Prepare version 0.15.0
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-08
- Updated: 2026-12-08
- Priority: P1
- Size: S

## Objective

Prepare a reviewed Superstep 0.15.0 release candidate from integrated develop at `61b34cc9`.

## Dependencies

- Dataset Formula exports and Relation columns (`TASK-0374`–`TASK-0380`), versioned Code node environments (`TASK-0381`), private Storage library MVP (`TASK-0382`–`TASK-0385`), Factory hygiene guards and mobile UX (`TASK-0386`–`TASK-0388`), and full codebase decomposition under the 600-line ceiling (`TASK-0389`–`TASK-0392`) have all merged into `develop`.
- Merge to develop, promotion to main, and artifact publication require explicit owner approval and passing checks.

## Acceptance Criteria

- Align server, frontend, Python SDK, CLI, and installer at `0.15.0`.
- Prepare TypeScript SDK `0.5.0` for Dataset relation definitions, relation credentials, and relation error codes, and React toolkit `0.1.6` adding `^0.5.0` peer compatibility while preserving `^0.2.0 || ^0.3.0 || ^0.4.0`.
- Update `CHANGELOG.md` with `## 0.15.0 (release candidate)` describing integrated features, refactorings under the 600-line ceiling, and migrations `0075–0078`.
- Verify package builds, workspace lint/tests, TypeScript SDK generation/typecheck/package smoke, npm pack dry-runs, Python SDK release tests, disposable SQLite Alembic upgrade from `0074` to `head` (`0078`), Factory hygiene, ID checks, and full GitHub Actions CI. Confirm candidate tags `v0.15.0`, `sdk-ts-v0.5.0`, and `sdk-react-v0.1.6` are unused.

## Validation Plan

- `git tag -l 'v0.15.0' 'sdk-ts-v0.5.0' 'sdk-react-v0.1.6'`
- `bash -n scripts/install.sh`
- `cd sdk/python && .venv/bin/pytest tests/test_release.py tests/test_cli.py tests/test_dataset.py`
- `npm run build && npm run lint && npm test`
- `npm run gen:check --workspace=@superstep/sdk && npm run typecheck --workspace=@superstep/sdk && npm run test:package --workspace=@superstep/sdk`
- `npm pack --dry-run --workspace=@superstep/sdk && npm pack --dry-run --workspace=@superstep/react`
- Disposable SQLite Alembic migration verification (`0074 -> 0078` + idempotent re-run)
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Previous release: `.factory-state/tasks/done/TASK-0373-release-0-14-0.md`
- Dataset Formula & Relation plan: `.factory-state/artifacts/PLAN-0020-dataset-formulas-and-relations.md`
- Review: `.factory-state/artifacts/REV-0382-TASK-0393-release-0-15-0.md`
- QA: `.factory-state/artifacts/QA-0382-TASK-0393-release-0-15-0.md`

## Publication Handoff

After approval and checked integration into `develop`, prepare a checked promotion PR to `main` with the final changelog release date. With owner publication approval, push immutable tags `v0.15.0`, `sdk-ts-v0.5.0`, and `sdk-react-v0.1.6` from the exact `main` release commit, publishing `@superstep/sdk` before `@superstep/react`. Verify PyPI, npm, and GHCR artifacts before publishing the GitHub Release notes. `@superstep/react-native` keeps its independent release cycle.

## Activity Log

- 2026-12-08: Owner confirmed preparing Superstep 0.15.0 release candidate (`0.15.0`, `@superstep/sdk 0.5.0`, `@superstep/react 0.1.6`) into `develop`.
- 2026-12-08: Allocated `TASK-0393`, `REV-0382`, `QA-0382`, created branch `factory/task-0393-release-0-15-0` from `develop`, and prepared task definition in `todo/`.
- 2026-12-08: Passed `factory ready`, moved `TASK-0393` to `doing/`, synchronized versions (`0.15.0`, `@superstep/sdk 0.5.0`, `@superstep/react 0.1.6`) and `CHANGELOG.md`, verified all workspace/SDK/CLI/Alembic/hygiene checks, wrote `REV-0382` and `QA-0382`, and moved `TASK-0393` to `review/`.
- 2026-12-08: Owner approved PR #454; moved `TASK-0393` to `done` for merge into `develop`.
