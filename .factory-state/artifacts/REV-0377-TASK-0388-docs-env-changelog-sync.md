# Review

## Metadata

- Project: superstep
- Review ID: REV-0377
- Task ID: TASK-0388
- Reviewer: Codex Review Agent
- Created: 2026-12-02
- Updated: 2026-12-02
- Outcome: approved for QA

## Review Scope

- Environment variable documentation & configuration parity: `docs/deploy/env-vars.md`, `docs/deploy/env-vars.vi.md`, `handbook/docs/en/reference/configuration.md`, `handbook/docs/vi/reference/configuration.md`, `.env.example`, `docker-compose.yml`
- Installer branch reference fixes (`develop` -> `main`): `README.md`, `scripts/install.sh`, `docs/deploy/README.md`, `docs/deploy/README.vi.md`, `handbook/docs/en/operate/cli.md`, `handbook/docs/vi/operate/cli.md`, `handbook/docs/en/operate/deploy.md`, `handbook/docs/vi/operate/deploy.md`
- Changelog & `origin/main` release record reconciliation: `CHANGELOG.md`, `.factory-state/tasks/done/TASK-0360-release-0-13-0.md`, `.factory-state/tasks/done/TASK-0373-release-0-14-0.md`

## Reference Artifacts

- `.factory-state/tasks/done/TASK-0388-docs-env-changelog-sync.md`
- `.factory/workflows/production-release-workflow.md`
- `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- `frontend/src/locales/vi-glossary.md`

## Findings

### Blocking

- None. No blocking findings exist.

### Non-Blocking

- Reconciled all file differences (`TASK-0360`, `TASK-0373`, and `0.14.0` changelog release heading) from `origin/main@796c7749` (`52bc6996`) onto `develop`; true Git ancestry convergence (`origin/main` as ancestor of `develop`) remains a clean no-conflict merge commit if desired before the next promotion release under `.factory/workflows/production-release-workflow.md`.

## Standards And Architecture Alignment

- **Module cohesion and size**: Documentation, environment config templates, changelog, and release artifacts only; no source modules modified or added.
- **Sibling surface consistency**: EN/VI documentation pairs (`docs/deploy/env-vars*.md`, `docs/deploy/README*.md`, `handbook/docs/{en,vi}/reference/configuration.md`, `handbook/docs/{en,vi}/operate/{cli,deploy}.md`) remain structurally identical and follow `vi-glossary.md` tone-mark rules.
- **Registry & config synchronization**: Code environment defaults (`STUDIO_ENABLE_CODE_NODES` `0` default in `backend/app/core/config.py`/Compose vs `1` override in `Dockerfile`, `STUDIO_ENABLE_CODE_ENVIRONMENTS=0`) and Dataset preview/rate-limit flags (`STUDIO_ENABLE_DATASET_FORMULAS=0`, `STUDIO_ENABLE_DATASET_RELATIONS=0`, `STUDIO_PUBLIC_DATASET_RATE_IP=120`, `STUDIO_PUBLIC_DATASET_RATE_LINK=300`) align across backend code, `.env.example`, `docker-compose.yml`, deploy docs, and handbook reference.

## Design Alignment

- No UI components or runtime assets modified.

## Validation Review

- Verified handbook EN/VI markdown parity, `zensical build` (`en` + `vi`), `check_images.py site`, `sdk/python/tests/test_release.py` (6 tests), `docker-compose.yml` YAML parsing, and grep check confirming zero remaining `develop/scripts/install.sh` references.

## Assumptions

- Target integration branch is `develop`; the public installer URL should point to `main` (`v0.14.0` production branch).

## Required Follow-Up

- None for this PR. Proceed to QA sign-off and await owner merge approval.

## Review Decision

Approved for QA.
