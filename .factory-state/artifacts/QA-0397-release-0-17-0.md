# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0397
- Task ID: TASK-0408
- QA Owner: AI Software Factory & Thái Quí Nguyễn (owner approved release)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: pass

## Validation Scope

`TASK-0408` on `factory/task-0408-release-0-17-0` against `origin/develop` (`2e86715a`): Superstep `0.17.0`, `@superstep/sdk 0.6.0`, and `@superstep/react 0.1.8` release preparation.

## Acceptance Criteria Coverage

- Criterion: App, frontend, Python SDK, CLI, and `scripts/install.sh` share version `0.17.0` cleanly.
  - Result: pass
  - Evidence: `sdk/python/.venv/bin/python -m pytest sdk/python/tests/test_release.py sdk/python/tests/test_storage.py` passed (`17 passed in 3.92s`).
- Criterion: `@superstep/sdk 0.6.0`, `@superstep/react 0.1.8`, and `frontend 0.17.0` build cleanly with synchronized lockfile and working package exports.
  - Result: pass
  - Evidence: `npm run build && npm run lint && npm test && node sdk/typescript/scripts/smoke-package.mjs` exited `0` (`ESM/CommonJS root, chat and server exports passed`, `@superstep/sdk`: `10` files / `121` tests).
- Criterion: `CHANGELOG.md`, `REQ-0106`, Factory hygiene, and artifact ID uniqueness pass cleanly.
  - Result: pass
  - Evidence: `factory validate --only hygiene` and `factory ids check --ref origin/develop` exited `0`.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| `sdk/python/.venv/bin/python -m pytest sdk/python/tests/test_release.py sdk/python/tests/test_storage.py` | Passed | `17 passed in 3.92s` |
| `npm run build && npm run lint && npm test && node sdk/typescript/scripts/smoke-package.mjs` | Passed | Exit `0` across `@superstep/sdk 0.6.0`, `@superstep/react 0.1.8`, `frontend 0.17.0`, and ESM/CJS export smoke check |
| `factory validate --only hygiene` & `factory ids check --ref origin/develop` | Passed | Executed cleanly |

## Gaps And Residual Risk

- Full CI suite (`CI/SDKs against a live backend`, Postgres, MinIO, Playwright shards) runs on GitHub Actions for this PR; promotion to `main`, release tags (`v0.17.0`, `sdk-ts-v0.6.0`, `sdk-react-v0.1.8`), and package publishing remain gated on explicit owner approval.

## QA Decision

pass
