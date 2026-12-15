# Task

## Metadata

- Project: superstep
- Task ID: TASK-0409
- Title: Clean backend production dependencies, optimize multi-stage Dockerfiles, and publish lightweight superstep-lite image
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-16
- Requirement IDs: REQ-0107
- Priority: P1
- Size: M

## Objective

Separate test-only packages from `backend/pyproject.toml` base dependencies, refactor root `Dockerfile` and `backend/Dockerfile` into clean multi-stage builds with a lightweight `lite` target (omitting Deno and disabling host Code nodes by default), and wire CI smoke tests, Trivy scans, GHCR `-lite` publishing, packaging tests, and EN/VI deploy documentation.

## Acceptance Criteria

- `backend/pyproject.toml` moves `pytest`, `pytest-cov`, `fakeredis`, `respx`, and `aiosmtpd` out of `[project].dependencies` into `[project.optional-dependencies].test` and `dev`, while keeping `pyyaml` and `jsonschema` in base dependencies and keeping `factory deps apply --allow-network` functional via `[project.optional-dependencies].test`.
- `.github/workflows/ci.yml` updates `attachment-s3` to install `.[s3,test]`.
- Root `Dockerfile` defines multi-stage targets `web`, `deno`, `py-builder`, `lite` (`STUDIO_ENABLE_CODE_NODES=0`, no Deno, `/opt/venv` production deps only, single `/app/app` copy), and default `full` (`FROM lite AS full`, Deno + TypeScript cache + `STUDIO_ENABLE_CODE_NODES=1`), keeping `scripts/check_deploy_configs.py` and existing PaaS defaults passing.
- `backend/Dockerfile` builds `/opt/venv` and static Docker CLI in a builder stage so `curl` and build-time clutter stay out of the final runtime image while preserving `uv`, `git`, `docker`, non-root `studio`, and `alembic.ini` + `app/migrations`.
- `.github/workflows/image.yml` builds, smoke-tests, Trivy-scans, and publishes `-lite` (`target: lite`) alongside existing images, and verifies `pytest` and `fakeredis` are absent from both `superstep:ci` and `superstep-lite:ci` while `deno` is absent from `superstep-lite:ci`.
- `backend/tests/test_packaging.py` enforces packaging and Dockerfile/workflow invariants; EN/VI deploy docs (`docs/deploy/README*.md`, `handbook/docs/{en,vi}/operate/deploy.md`) and `CHANGELOG.md` document `superstep-lite` and slim packaging.

## Validation Plan

- `cd backend && .venv/bin/python -m pytest tests/test_packaging.py tests/test_layers.py tests/test_api_envelope.py tests/test_health_version.py -q`
- `backend/.venv/bin/python scripts/check_deploy_configs.py`
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python3 check_images.py site`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate`

## Related Artifacts

- `.factory-state/artifacts/REQ-0107-slim-packaging-async-concurrency.md`
- `.factory-state/tasks/todo/TASK-0410-async-runtime-concurrency.md`
- `.factory-state/artifacts/REV-0398-slim-packaging-lite-image.md`
- `.factory-state/artifacts/QA-0398-slim-packaging-lite-image.md`

## Activity Log

- 2026-12-15: Created `TASK-0409` under `REQ-0107`.
- 2026-12-15: Removed test-only dependencies from `backend/pyproject.toml` base dependencies (moved to `test`/`dev` extras), updated `attachment-s3` CI to `.[s3,test]`, refactored `Dockerfile` (`lite` + `full` targets) and `backend/Dockerfile` to clean multi-stage builds, wired `-lite` CI build/smoke/Trivy/publish in `.github/workflows/image.yml`, added `backend/tests/test_packaging.py`, updated EN/VI deploy docs + `CHANGELOG.md`, and passed local pytest (`12 passed`), `check_deploy_configs.py` (`12 deploy files OK`), handbook EN/VI builds, `REV-0398`, and `QA-0398`.
- 2026-12-16: Owner approved PR #476 merge after 25/25 CI checks passed; moved `TASK-0409` to `done`.
