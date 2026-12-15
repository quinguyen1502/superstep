# Review

## Metadata

- Project: superstep
- Review ID: REV-0397
- Task ID: TASK-0408
- Reviewer: AI Software Factory & Thái Quí Nguyễn (owner approved release)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: approved

## Review Scope

`factory/task-0408-release-0-17-0` against `origin/develop` (`2e86715a`):
- Core version bump (`0.16.1` -> `0.17.0`): `backend/pyproject.toml`, `frontend/package.json`, `sdk/python/src/superstep/_version.py`, `scripts/install.sh`, `sdk/python/tests/test_release.py`.
- SDK & React bumps: `sdk/typescript/package.json` + `sdk/typescript/src/client.ts` + `sdk/typescript/scripts/smoke-package.mjs` (`0.5.0` -> `0.6.0`), `packages/react/package.json` (`0.1.7` -> `0.1.8`, `@superstep/sdk` peer range expanded with `|| ^0.6.0`), `frontend/package.json` (`@superstep/react` -> `0.1.8`), `package-lock.json` (workspace entries synchronized with zero unrelated churn).
- Release & requirement records: `CHANGELOG.md` (`0.17.0` notes and migrations `0080`–`0082` upgrade section) and `.factory-state/artifacts/REQ-0106-storage-phase-2.md` (`Status: Implemented`).

## Reference Artifacts

- `.factory-state/artifacts/REQ-0106-storage-phase-2.md`
- `.factory-state/tasks/done/TASK-0408-release-0-17-0.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- None.

## Architecture, Release & Packaging Alignment

- **Version Parity**: Server, frontend, Python SDK, CLI, and `scripts/install.sh` all align cleanly on `0.17.0`; `test_release.py` verifies parity.
- **SDK & React Semver Alignment**: `@superstep/sdk 0.6.0` reflects the additive `StorageClient`, Public v1 Storage types, and `STORAGE_*` error codes; `@superstep/react 0.1.8` ships the `storage` node icon addition and expands peer compatibility cleanly through `^0.6.0`; `@superstep/react-native 0.1.0` stays unchanged (`sdk-rn-v0.1.0` already published).
- **Migrations & Changelog**: `CHANGELOG.md` clears `## Unreleased` cleanly into `## 0.17.0 (2026-12-15)` and highlights migrations `0080`–`0082` in the upgrade instructions.

## Review Decision

approved
