# Task

## Metadata

- Project: superstep
- Task ID: TASK-0408
- Title: Prepare Superstep 0.17.0 release on develop
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Requirement IDs: REQ-0106
- Priority: P1
- Size: S

## Objective

Prepare the Superstep **0.17.0** release candidate on `develop` before main integration and immutable tagging (`v0.17.0`, `sdk-ts-v0.6.0`, `sdk-react-v0.1.8`), covering Storage Phase 2 (`TASK-0402`–`TASK-0405`), inline Dataset and Storage workflow grants (`TASK-0406`), and Storage code export (`TASK-0407`).

## Acceptance Criteria

- Shared app, frontend, Python SDK, CLI, and `scripts/install.sh` version is `0.17.0`; `sdk/python/tests/test_release.py` assertions match `0.17.0`.
- TypeScript SDK (`@superstep/sdk`) version is `0.6.0` across `sdk/typescript/package.json`, `sdk/typescript/src/client.ts`, and `sdk/typescript/scripts/smoke-package.mjs` (verifying `StorageClient` export).
- React toolkit (`@superstep/react`) version is `0.1.8`, `frontend/package.json` depends on `@superstep/react` `0.1.8`, and `@superstep/react` peerDependencies include `@superstep/sdk` `^0.6.0`.
- `package-lock.json` workspace entries match updated versions with no unrelated lockfile churn.
- `CHANGELOG.md` documents `0.17.0 (2026-12-15)` and upgrade notes (`0080`–`0082`); `REQ-0106` status is `Implemented`.
- Python release/storage tests, full frontend/SDK build + lint + tests + `smoke-package.mjs`, Factory hygiene/ID checks, and GitHub Actions CI pass cleanly before merge approval.

## Validation Plan

- `sdk/python/.venv/bin/python -m pytest sdk/python/tests/test_release.py sdk/python/tests/test_storage.py`
- `npm run build && npm run lint && npm test`
- `node sdk/typescript/scripts/smoke-package.mjs`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/artifacts/REV-0397-release-0-17-0.md`
- `.factory-state/artifacts/QA-0397-release-0-17-0.md`

## Activity Log

- 2026-12-15: Created `TASK-0408` on branch `factory/task-0408-release-0-17-0`.
- 2026-12-15: Bumped app/Python SDK/CLI/installer to `0.17.0`, `@superstep/sdk` to `0.6.0`, and `@superstep/react` to `0.1.8`; updated `CHANGELOG.md`, `package-lock.json`, and `REQ-0106`; verified Python release/storage tests, workspace build/lint/test + smoke check, Factory checks, `REV-0397`, and `QA-0397`; moved `TASK-0408` to `qa`.
- 2026-12-15: Owner confirmed and approved Superstep `0.17.0` release after 24/24 CI checks passed on PR #474; moved `TASK-0408` to `done`.
