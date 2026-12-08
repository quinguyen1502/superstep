# Task

## Metadata

- Project: superstep
- Task ID: TASK-0398
- Title: Prepare version 0.16.0
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-09
- Updated: 2026-12-09
- Priority: P1
- Size: S

## Objective

Prepare a reviewed Superstep 0.16.0 release candidate from integrated `develop` at `277f71be`.

## Dependencies

- Mobile dataset detail screen and default-on Storage with demo Storage seed (`TASK-0395`), Workflow Library upgrade (20 built-in templates, category filters, requirement badges, sanitize fixes, and export parity — `TASK-0396`), and Studio Authoring MCP (`/mcp/studio`, 18 non-destructive tools) with PAT + OAuth 2.1 PKCE and `superstep mcp --studio` (`TASK-0397`) have all merged into `develop`.
- Merge to `develop`, promotion to `main`, and artifact publication require explicit owner approval and passing checks.

## Acceptance Criteria

- Align server (`backend/pyproject.toml`), frontend (`frontend/package.json` + `package-lock.json` frontend entry), Python SDK/CLI (`sdk/python/src/superstep/_version.py` + `sdk/python/tests/test_release.py`), and installer (`scripts/install.sh`) at `0.16.0`.
- Keep `@superstep/sdk` (`0.5.0`), `@superstep/react` (`0.1.6`), and `@superstep/react-native` unchanged since zero files changed in those packages after `v0.15.0`.
- Update `CHANGELOG.md` with `## 0.16.0 (release candidate)` describing Studio Authoring MCP (`/mcp/studio`) with OAuth 2.1 + PAT, the expanded Workflow Template Library, the mobile Dataset detail screen with default-on Storage (`STUDIO_ENABLE_STORAGE=1`), and migration `0079_mcp_oauth`.
- Verify package builds, workspace lint/tests, Python CLI/release tests, disposable SQLite Alembic upgrade from `0078_storage_workflow_grants` to `head` (`0079_mcp_oauth`), backend architecture/API envelope tests, Factory hygiene, ID checks, and full GitHub Actions CI. Confirm candidate tag `v0.16.0` is unused.

## Validation Plan

- `git tag -l 'v0.16.0'`
- `bash -n scripts/install.sh`
- `cd sdk/python && .venv/bin/pytest tests/test_release.py tests/test_cli.py` and `PYTHONPATH=src ../../backend/.venv/bin/pytest tests/test_cli_mcp.py`
- `npm run build && npm run lint && npm test`
- Disposable SQLite Alembic migration verification (`0078_storage_workflow_grants -> 0079_mcp_oauth` + idempotent re-run)
- `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Previous release: `.factory-state/tasks/done/TASK-0393-release-0-15-0.md`
- Mobile Dataset detail & default-on Storage: `.factory-state/tasks/done/TASK-0395-mobile-dataset-detail-and-demo-storage.md`
- Workflow Library upgrade: `.factory-state/tasks/done/TASK-0396-workflow-library-upgrade.md`
- Studio Authoring MCP & OAuth 2.1: `.factory-state/tasks/done/TASK-0397-studio-authoring-mcp-oauth.md`
- Review: `.factory-state/artifacts/REV-0387-TASK-0398-release-0-16-0.md`
- QA: `.factory-state/artifacts/QA-0387-TASK-0398-release-0-16-0.md`

## Publication Handoff

After owner approval and checked integration into `develop`, prepare a checked promotion PR to `main` updating `CHANGELOG.md` to the release date (`2026-12-09`). With owner publication approval, push immutable tag `v0.16.0` from the exact `main` release commit, then verify PyPI (`superstep`) and GHCR images before publishing the GitHub Release notes. `@superstep/sdk` (`0.5.0`), `@superstep/react` (`0.1.6`), and `@superstep/react-native` stay unchanged and are not tagged or republished.

## Activity Log

- 2026-12-09: Owner requested preparing Superstep `0.16.0` release candidate alongside merged-branch cleanup.
- 2026-12-09: Allocated `TASK-0398`, `REV-0387`, `QA-0387`, created branch `factory/task-0398-release-0-16-0` from `develop` (`277f71be`), and created task definition in `todo/`.
- 2026-12-09: Passed `factory ready`, moved `TASK-0398` to `doing/`, and started aligning `0.16.0` version files and `CHANGELOG.md`.
- 2026-12-09: Updated 6 version files and `CHANGELOG.md`, passed all local release/build/lint/test/migration/hygiene checks, recorded `REV-0387` and `QA-0387`, and moved `TASK-0398` to `review/`.
- 2026-12-09: Owner explicitly approved PR #461, promotion to `main`, and `v0.16.0` publication; moved `TASK-0398` to `done` and finalized `CHANGELOG.md` date (`2026-12-09`).
