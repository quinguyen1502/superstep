# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0398
- Task ID: TASK-0409
- QA Owner: AI Software Factory & Thái Quí Nguyễn (owner approved merge)
- Created: 2026-12-15
- Updated: 2026-12-16
- Outcome: pass

## Validation Scope

`TASK-0409` on `factory/task-0409-slim-packaging-lite-image` against `origin/develop` (`d020a622`): Python backend dependency hygiene, multi-stage `Dockerfile` (`lite` + `full` default) and `backend/Dockerfile`, GitHub Actions `image.yml` and `ci.yml` updates, `test_packaging.py`, EN/VI deploy docs, and `CHANGELOG.md`.

## Acceptance Criteria Coverage

- Criterion: `backend/pyproject.toml` excludes test-only packages from base dependencies, retains runtime deps (`pyyaml`, `jsonschema`), defines `test` + `dev` extras, and keeps `attachment-s3` CI working.
  - Result: pass
  - Evidence: `backend/tests/test_packaging.py::test_pyproject_excludes_test_dependencies_from_runtime` and `test_workflows_cover_lite_image_and_s3_test_extras` passed locally (`12 passed` combined with layer/envelope/health suites).
- Criterion: Multi-stage `Dockerfile` (`lite` + `full` default) and `backend/Dockerfile` eliminate test deps and build tools while preserving PaaS deploy configs.
  - Result: pass
  - Evidence: `backend/tests/test_packaging.py::test_dockerfiles_use_clean_multi_stage_builds` passed and `scripts/check_deploy_configs.py` reported `12 deploy files OK`. Full container build, SQLite/Postgres smoke tests, and Trivy scans run in GitHub Actions `Image` workflow (`docker` daemon is absent locally).
- Criterion: EN/VI deploy docs, handbook builds, and Factory hygiene pass cleanly.
  - Result: pass
  - Evidence: Zensical EN (`2.13s`) and VI (`2.19s`) builds reported `No issues found` and `check_images.py site` reported `all images found`; `factory validate --only hygiene` and `factory ids check --ref origin/develop` exited `0`.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| Backend pytest (`test_packaging.py`, `test_layers.py`, `test_api_envelope.py`, `test_health_version.py`) | Passed | `12 passed` in `5.66s` |
| Deploy config validator (`scripts/check_deploy_configs.py`) | Passed | `12 deploy files OK` |
| Handbook Zensical EN & VI builds + `check_images.py site` | Passed | EN `2.13s`, VI `2.19s` (`No issues found`), `all images found` |
| `factory validate --only hygiene` & `factory ids check --ref origin/develop` | Passed | Clean hygiene and unique artifact IDs |

## Gaps And Residual Risk

- Docker daemon is unavailable on the local workstation (`NO_DOCKER`); multi-stage `superstep:ci` and `superstep-lite:ci` image builds, SQLite/Postgres/remote-sandbox smoke tests, Trivy scans, and `factory deps apply --allow-network` are verified by GitHub Actions on the open PR.

## QA Decision

pass
