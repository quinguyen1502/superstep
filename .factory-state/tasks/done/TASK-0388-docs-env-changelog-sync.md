# Task

## Metadata

- Project: superstep
- Task ID: TASK-0388
- Title: Sync env vars, deploy/handbook docs, installer URLs, and 0.14.0 release records
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-02
- Updated: 2026-12-02
- Priority: P1
- Size: M
- Architecture IDs: DEC-0104

## Objective

Synchronize deployment documentation, `.env.example`, `docker-compose.yml`, bilingual handbook reference pages, installer branch references (`main`), `CHANGELOG.md`, and `origin/main` release task activity logs (`52bc6996`) on `develop` so documentation, configuration defaults, and release history match codebase reality and reconcile file parity with `origin/main` (`796c7749`).

## Acceptance Criteria

- `docs/deploy/env-vars.md` and `docs/deploy/env-vars.vi.md` clarify the backend/Compose default (`0`) vs all-in-one image override (`1`) for `STUDIO_ENABLE_CODE_NODES`, include `STUDIO_ENABLE_CODE_ENVIRONMENTS` in both locales, and document `STUDIO_ENABLE_DATASET_FORMULAS`, `STUDIO_ENABLE_DATASET_RELATIONS`, `STUDIO_PUBLIC_DATASET_RATE_IP`, and `STUDIO_PUBLIC_DATASET_RATE_LINK`.
- `handbook/docs/en/reference/configuration.md` and `handbook/docs/vi/reference/configuration.md` document `STUDIO_ENABLE_CODE_ENVIRONMENTS`, `STUDIO_PUBLIC_DATASET_RATE_IP`, and `STUDIO_PUBLIC_DATASET_RATE_LINK` matching EN/VI parity.
- `.env.example` and `docker-compose.yml` declare and pass `STUDIO_ENABLE_DATASET_FORMULAS`, `STUDIO_ENABLE_DATASET_RELATIONS`, `STUDIO_PUBLIC_DATASET_RATE_IP`, and `STUDIO_PUBLIC_DATASET_RATE_LINK` with safe defaults.
- All 8 `scripts/install.sh` curl URLs across `README.md`, `scripts/install.sh`, `docs/deploy/README*.md`, and `handbook/docs/{en,vi}/operate/{cli,deploy}.md` point to `main` instead of `develop`.
- `CHANGELOG.md` adopts `## 0.14.0 (2026-11-28)` matching `origin/main` (`52bc6996`) and populates `## Unreleased` with post-`0.14.0` changes (`TASK-0374`–`TASK-0387`, migrations `0075–0078`).
- `.factory-state/tasks/done/TASK-0360-release-0-13-0.md` and `.factory-state/tasks/done/TASK-0373-release-0-14-0.md` sync the missing release-staging activity log entries from `origin/main` (`52bc6996`), reconciling file parity with `origin/main` (`796c7749`) on `develop`.
- Handbook EN/VI page parity, strict `zensical build` (`en` + `vi`), `check_images.py`, `sdk/python/tests/test_release.py`, Compose YAML parsing, zero remaining `develop/scripts/install.sh` hits, `factory validate --only hygiene`, and `factory ids check --ref origin/develop` all pass.

## Validation Plan

- `cd handbook && diff <(cd docs/en && find . -name '*.md' | sort) <(cd docs/vi && find . -name '*.md' | sort)`
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site`
- `"$PWD/backend/.venv/bin/pytest" sdk/python/tests/test_release.py`
- `"$PWD/backend/.venv/bin/python" -c "import yaml; yaml.safe_load(open('docker-compose.yml')); print('COMPOSE_YAML_OK')"`
- `grep -rn "develop/scripts/install.sh" README*.md scripts/ docs/ handbook/docs/ || true`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- Production release workflow: `.factory/workflows/production-release-workflow.md`
- Sync & hygiene decision: `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- Review: `.factory-state/artifacts/REV-0377-TASK-0388-docs-env-changelog-sync.md`
- QA: `.factory-state/artifacts/QA-0377-TASK-0388-docs-env-changelog-sync.md`

## Activity Log

- 2026-12-02: Owner approved PR #448 merge and continuing with PR 3 on `develop`.
- 2026-12-02: Allocated `TASK-0388`, `REV-0377`, `QA-0377` and created branch `factory/task-0388-docs-env-changelog-sync` from `develop`.
- 2026-12-02: Synchronized env var docs/templates (`docs/deploy/env-vars*.md`, `handbook/docs/{en,vi}/reference/configuration.md`, `.env.example`, `docker-compose.yml`), updated all 8 `install.sh` references to `main`, updated `CHANGELOG.md` and `TASK-0360`/`TASK-0373` release logs from `origin/main` (`52bc6996`), and verified all handbook, release, and hygiene checks (`REV-0377`, `QA-0377`).
- 2026-12-02: Owner approved PR #449 merge; moved `TASK-0388` to `done` and updated `QA-0377` (`passed to done`) for single-commit squash merge into `develop`.
