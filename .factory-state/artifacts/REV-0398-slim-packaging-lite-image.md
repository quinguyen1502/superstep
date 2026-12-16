# Review

## Metadata

- Project: superstep
- Review ID: REV-0398
- Task ID: TASK-0409
- Reviewer: AI Software Factory & Thái Quí Nguyễn (owner approved merge)
- Created: 2026-12-15
- Updated: 2026-12-16
- Outcome: approved

## Review Scope

`factory/task-0409-slim-packaging-lite-image` against `origin/develop` (`d020a622`):
- Packaging & CI dependencies: `backend/pyproject.toml`, `.github/workflows/ci.yml`.
- Multi-stage container images & image CI/CD: `Dockerfile`, `backend/Dockerfile`, `.github/workflows/image.yml`.
- Packaging test & docs: `backend/tests/test_packaging.py`, `docs/deploy/README.md`, `docs/deploy/README.vi.md`, `handbook/docs/en/operate/deploy.md`, `handbook/docs/vi/operate/deploy.md`, `CHANGELOG.md`.

## Reference Artifacts

- `.factory-state/artifacts/REQ-0107-slim-packaging-async-concurrency.md`
- `.factory-state/tasks/doing/TASK-0409-slim-packaging-lite-image.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- None.

## Architecture, Security & Hygiene Alignment

- **Production Dependency Separation**: Removed `pytest`, `pytest-cov`, `fakeredis`, `respx`, and `aiosmtpd` from `backend/pyproject.toml` `[project].dependencies` while keeping runtime dependencies (`pyyaml`, `jsonschema`) and adding `[project.optional-dependencies].test` so `factory deps apply` and MinIO `attachment-s3` CI (`[s3,test]`) continue working seamlessly.
- **Multi-Stage Containers**: Root `Dockerfile` cleanly separates `web`, `deno`, `py-builder`, `lite` (`STUDIO_ENABLE_CODE_NODES=0`, zero Deno/test deps, editable `-e ".[s3]"` pointing directly to `/app`), and default `full` (`FROM lite AS full` keeping backward compatibility for PaaS templates and Compose). `backend/Dockerfile` keeps `curl` out of the runtime image while preserving `git`, `docker` CLI, `uv`, non-root `studio`, and `alembic.ini` + migrations.
- **Documentation & Hygiene**: EN/VI deploy docs stay synchronized (`docs/deploy/README*.md`, `handbook/docs/{en,vi}/operate/deploy.md`), `CHANGELOG.md` uses `## Unreleased`, and all edited/created files are well under the 600-line ceiling with zero Factory IDs in product files.

## Review Decision

approved
