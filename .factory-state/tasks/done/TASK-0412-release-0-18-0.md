# Task

## Metadata

- Project: superstep
- Task ID: TASK-0412
- Title: Prepare Superstep 0.18.0 release on develop
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-16
- Updated: 2026-12-16
- Requirement IDs: REQ-0107
- Depends On: TASK-0411
- Priority: P1
- Size: S

## Objective

Prepare the Superstep **0.18.0** release candidate on `develop` before `main` promotion and immutable tagging (`v0.18.0`), shipping slim packaging and the `superstep-lite` container image (`TASK-0409`), async workflow runtime and DB/threadpool tuning (`TASK-0410`), and SNI-isolated HTTP Tool pooling, literal-IP SSRF fast path, and asyncio executor tuning (`TASK-0411`). `@superstep/sdk` (**0.6.0**), `@superstep/react` (**0.1.8**), and `@superstep/react-native` (**0.1.0**) are unchanged and are not republished.

## Acceptance Criteria

- Shared app, frontend, Python SDK, CLI, and `scripts/install.sh` version is `0.18.0`; `sdk/python/tests/test_release.py` assertions match `0.18.0`.
- `package-lock.json` workspace `"frontend"` entry is `0.18.0` with no unrelated lockfile churn; `@superstep/sdk`, `@superstep/react`, and `@superstep/react-native` versions remain unchanged.
- `CHANGELOG.md` promotes `## Unreleased` changes into `## 0.18.0 (2026-12-16)` with upgrade guidance (zero new database migrations, optional `superstep-lite:0.18.0`, safe defaults for new concurrency/pool variables) and no Factory IDs.
- Python release tests, backend packaging/layer/envelope tests, frontend build, Factory hygiene/ID checks, and GitHub Actions CI pass cleanly before merge approval.

## Validation Plan

- `PYTHONPATH=sdk/python/src backend/.venv/bin/python -m pytest sdk/python/tests/test_release.py -q`
- `cd backend && .venv/bin/python -m pytest tests/test_packaging.py tests/test_layers.py tests/test_api_envelope.py -q`
- `npm run build`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0107-slim-packaging-async-concurrency.md`
- `.factory-state/tasks/done/TASK-0409-slim-packaging-lite-image.md`
- `.factory-state/tasks/done/TASK-0410-async-runtime-concurrency.md`
- `.factory-state/tasks/done/TASK-0411-http-pool-executor-tuning.md`
- `.factory-state/artifacts/REV-0401-release-0-18-0.md`
- `.factory-state/artifacts/QA-0401-release-0-18-0.md`

## Activity Log

- 2026-12-16: Created `TASK-0412` on branch `factory/task-0412-release-0-18-0`.
- 2026-12-16: Bumped server, frontend, Python SDK, CLI, and `scripts/install.sh` to `0.18.0`; promoted `CHANGELOG.md` entries under `0.18.0 (2026-12-16)` with upgrade guidance; passed `test_release.py` (`6 passed`), backend packaging/layer/envelope tests (`11 passed`), workspace build/lint/vitest (`46 files, 203 passed`), `REV-0401`, and `QA-0401`; moved `TASK-0412` to `review`.
- 2026-12-16: Owner approved Superstep `0.18.0` release after 24/24 CI checks passed on PR #479; moved `TASK-0412` to `done` on PR #479.
