# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0377
- Task ID: TASK-0388
- QA Owner: Codex QA Agent
- Created: 2026-12-02
- Updated: 2026-12-02
- Outcome: passed to done

## Validation Scope

Verification of documentation, configuration template, Compose environment, installer branch URL (`main`), `CHANGELOG.md`, and `origin/main` release record synchronization (`TASK-0360`, `TASK-0373`).

## Acceptance Criteria Coverage

- Criterion: `docs/deploy/env-vars.md` and `docs/deploy/env-vars.vi.md` document Code and Dataset environment flags and clarify defaults accurately.
  - Result: Pass
  - Evidence: Inspected both files; `STUDIO_ENABLE_CODE_NODES` explains image (`1`) vs backend/Compose (`0`), `STUDIO_ENABLE_CODE_ENVIRONMENTS` exists in both locales, and the Dataset sections list all 4 Dataset flags/rate limits matching `backend/app/core/config.py`.
- Criterion: `handbook/docs/{en,vi}/reference/configuration.md` parity & `.env.example` / `docker-compose.yml` coverage.
  - Result: Pass
  - Evidence: Handbook EN/VI `diff` returned zero differences; `zensical build` (EN 2.08s, VI 2.15s) and `check_images.py site` (`all images found`) passed cleanly; `docker-compose.yml` YAML parse check (`COMPOSE_YAML_OK`) passed cleanly.
- Criterion: All 8 `scripts/install.sh` curl URLs point to `main`.
  - Result: Pass
  - Evidence: `! grep -rn "develop/scripts/install.sh" README*.md scripts/ docs/ handbook/docs/` exited 0 with zero matches; `pytest sdk/python/tests/test_release.py` passed 6/6 tests.
- Criterion: `CHANGELOG.md` and `TASK-0360`/`TASK-0373` activity logs reconciled with `origin/main@52bc6996` and post-`0.14.0` `develop` work.
  - Result: Pass
  - Evidence: `CHANGELOG.md` updated to `## 0.14.0 (2026-11-28)` with `## Unreleased` covering `TASK-0374`–`TASK-0388` and migrations `0075–0078`; `TASK-0360` and `TASK-0373` match `52bc6996`. `factory validate --only hygiene` and `factory ids check --ref origin/develop` exited 0.

## Checks Performed

- `cd handbook && diff <(cd docs/en && find . -name '*.md' | sort) <(cd docs/vi && find . -name '*.md' | sort)` -> exit 0 (zero diff)
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site` -> exit 0 (`No issues found`, `all images found`)
- `"$PWD/backend/.venv/bin/pytest" sdk/python/tests/test_release.py` -> **6 passed** (3.33s, exit 0)
- `"$PWD/backend/.venv/bin/python" -c "import yaml; yaml.safe_load(open('docker-compose.yml')); print('COMPOSE_YAML_OK')"` -> `COMPOSE_YAML_OK` (exit 0)
- `! grep -rn "develop/scripts/install.sh" README*.md scripts/ docs/ handbook/docs/` -> exit 0 (zero remaining matches)
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene` -> exit 0
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop` -> exit 0

## Defects

- None found.

## Gaps Or Untested Areas

- Full backend/frontend CI workflows (`.github/workflows/ci.yml`, `handbook.yml`, `factory-verify.yml`, `factory-pr-text.yml`) will execute on the opened Draft PR.

## Residual Risk

- Low risk; changes are limited to docs, configuration templates, changelog, and release-history artifacts.

## Assumptions

- Target integration branch is `develop`; production installer points to `main`.
