# Task

## Metadata

- Project: superstep
- Task ID: TASK-0400
- Title: Release Superstep 0.16.1 and @superstep/react 0.1.7
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Priority: P1
- Size: S

## Objective

Prepare, validate, and release Superstep `0.16.1` and `@superstep/react 0.1.7` from integrated `develop` at `207a5a34`.

## Dependencies

- Mobile UI polish (`TASK-0399`: Datasets mobile list layout, Storage mobile 2-screen UX, shared Alert icon alignment + Approvals status banner, inline mobile `FilterBar` selects, Studio MCP code block copy button) merged into `develop` at `207a5a34`.
- Superstep `0.16.0` (`TASK-0398`) is on `main` (`f9279a88`, tagged `v0.16.0`).
- Merge to `develop`, promotion to `main`, and artifact publication authorized by the owner.

## Acceptance Criteria

- Align server (`backend/pyproject.toml`), frontend (`frontend/package.json` and `package-lock.json` frontend entry), Python SDK/CLI (`sdk/python/src/superstep/_version.py` and `sdk/python/tests/test_release.py`), and installer (`scripts/install.sh`) at `0.16.1`.
- Bump `@superstep/react` (`packages/react/package.json`, `frontend/package.json` dependency, and `package-lock.json` entries) to `0.1.7` for the `packages/react/src/ui/alert.tsx` fix. Keep `@superstep/sdk` (`0.5.0`) and `@superstep/react-native` unchanged and untagged.
- Update `CHANGELOG.md` with `## 0.16.1 (2026-12-15)` (English, zero Factory artifact IDs) summarizing changed/fixed mobile UI and Alert alignment items and noting no new database migrations since `0.16.0`.
- Verify `git tag -l 'v0.16.1' 'sdk-react-v0.1.7'` is empty, zero remaining `0.16.0` version literals in product files, `bash -n scripts/install.sh`, Python SDK release/CLI tests, `npm run build && npm run lint && npm test`, `npm pack --dry-run --workspace=@superstep/react`, backend architecture/API envelope tests, Factory hygiene, ID checks, and GitHub Actions CI.
- Merge into `develop`, promote `develop` -> `main` via `--merge`, push immutable annotated tags `v0.16.1` and `sdk-react-v0.1.7` on the `main` release SHA, verify PyPI/npm/GHCR publication workflows, and publish GitHub Release `Superstep 0.16.1`.

## Validation Plan

- `git tag -l 'v0.16.1' 'sdk-react-v0.1.7'`
- `git grep -n "0\.16\.0" -- ':!.factory-state/' ':!CHANGELOG.md' ':!examples/react-native/package-lock.json'`
- `bash -n scripts/install.sh`
- `cd sdk/python && .venv/bin/pytest tests/test_release.py tests/test_cli.py -q`
- `npm run build && npm run lint && npm test`
- `npm pack --dry-run --workspace=@superstep/react`
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py -q`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Previous release: `.factory-state/tasks/done/TASK-0398-release-0-16-0.md`
- Mobile UI polish: `.factory-state/tasks/done/TASK-0399-mobile-ui-alignment-polish.md`
- Review: `.factory-state/artifacts/REV-0389-TASK-0400-release-0-16-1.md`
- QA: `.factory-state/artifacts/QA-0389-TASK-0400-release-0-16-1.md`

## Activity Log

- 2026-12-15: Owner authorized releasing `0.16.1` (including `@superstep/react 0.1.7` for `packages/react/src/ui/alert.tsx`).
- 2026-12-15: Updated version files to `0.16.1` and `@superstep/react 0.1.7`, updated `CHANGELOG.md`, verified local builds/lint/tests/packaging/backend checks (`24` Python SDK, `201` frontend, `22` react, `118` ts-sdk, `8` backend), recorded `REV-0389` and `QA-0389`, and moved `TASK-0400` to `done` on the release PR per owner's release authorization.
