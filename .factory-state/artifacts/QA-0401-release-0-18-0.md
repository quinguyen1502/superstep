# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0401
- Task ID: TASK-0412
- QA Owner: AI Software Factory & Thái Quí Nguyễn (owner approved merge)
- Created: 2026-12-16
- Updated: 2026-12-16
- Outcome: pass

## Validation Scope

`TASK-0412` on `factory/task-0412-release-0-18-0` against `origin/develop` (`afd992bc`): version bump and release preparation for Superstep **0.18.0**.

## Acceptance Criteria Coverage

- Criterion: Server, frontend, Python SDK/CLI, and `scripts/install.sh` share version `0.18.0`, while unchanged JS/TS packages stay untouched and lockfile diff stays minimal.
  - Result: pass
  - Evidence: `PYTHONPATH=sdk/python/src backend/.venv/bin/python -m pytest sdk/python/tests/test_release.py -q` passed (`6 passed`).
- Criterion: Backend packaging/layer/envelope tests, frontend + workspace builds, lint, and unit tests pass after the version bump.
  - Result: pass
  - Evidence: `backend/tests/test_packaging.py tests/test_layers.py tests/test_api_envelope.py` passed (`11 passed`); `npm run build --workspace=frontend` succeeded; `npm run lint --workspace=frontend` passed; `npm run test --workspace=frontend` passed (`46 files, 203 passed`).
- Criterion: Factory hygiene and unique artifact ID checks pass.
  - Result: pass
  - Evidence: `factory validate --only hygiene` and `factory ids check --ref origin/develop` exited `0`.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| Python SDK & installer release suite (`sdk/python/tests/test_release.py`) | Passed | `6 passed` |
| Backend packaging, layer & envelope suite (`test_packaging.py`, `test_layers.py`, `test_api_envelope.py`) | Passed | `11 passed` |
| Workspace build (`npm run build --workspace=frontend`) | Passed | `@superstep/sdk`, `@superstep/react`, and Vite bundles built cleanly |
| Frontend lint & vitest (`npm run lint`, `npm run test`) | Passed | `0` lint errors; `46 files, 203 passed` |
| `factory validate --only hygiene` & `factory ids check --ref origin/develop` | Passed | Exited `0` |

## Gaps And Residual Risk

- Full multi-job GitHub Actions CI matrix runs on the release PR before merge approval; GHCR container publishing (`superstep:0.18.0`, `superstep-lite:0.18.0`) and PyPI publishing (`superstep==0.18.0`) trigger only when the `v0.18.0` tag is pushed after merging into `main`.

## QA Decision

pass
