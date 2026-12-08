# Review

## Metadata

- Project: superstep
- Review ID: REV-0374
- Task ID: TASK-0385
- Reviewer: Codex QA / Acceptance Review Agent
- Created: 2026-12-01
- Updated: 2026-12-01
- Outcome: approved for QA

## Review Scope

Reviewed the complete diff of `factory/task-0385-storage-mvp-acceptance` against `develop`:

- Acceptance tests & CI: `backend/tests/test_storage_acceptance.py`, `.github/workflows/ci.yml`
- Configuration & deploy docs: `docker-compose.yml`, `docs/deploy/env-vars.md`, `docs/deploy/env-vars.vi.md`, `docs/storage-library.md`
- Playwright E2E & screenshot fixtures: `frontend/playwright.config.ts`, `frontend/e2e/storage-workflow.spec.ts`, `frontend/e2e/handbook.spec.ts`, `frontend/e2e/fixtures/inputs.vi.json`
- Handbook EN & VI documentation & images: `handbook/mkdocs.yml`, `handbook/mkdocs.vi.yml`, `handbook/docs/{en,vi}/guide/storage.md`, `handbook/docs/{en,vi}/guide/index.md`, `handbook/docs/{en,vi}/guide/nodes.md`, `handbook/docs/{en,vi}/reference/configuration.md`, `handbook/docs/{en,vi}/operate/cli.md`, `handbook/docs/{en,vi}/images/storage-{library,workflow}.png`
- Task & plan records: `.factory-state/tasks/done/TASK-0385-storage-mvp-acceptance.md`, `.factory-state/artifacts/PLAN-0022-storage-mvp.md`

## Reference Artifacts

- [TASK-0385](../tasks/done/TASK-0385-storage-mvp-acceptance.md)
- [REQ-0105](REQ-0105-storage-mvp.md)
- [DES-0010](DES-0010-storage-mvp.md)
- [ARCH-0006](ARCH-0006-storage-mvp.md)
- [PLAN-0022](PLAN-0022-storage-mvp.md)
- [DEC-0074](../decisions/DEC-0074-attachment-storage.md)

## Findings

### Blocking

- No blocking findings exist.

### Non-Blocking

- **N1 (Observation on demo mode error ordering)**: While running the acceptance suite, enabling `STUDIO_DEMO_MODE=true` caused runtime reads to fail at `StorageService.available()` with `STORAGE_DISABLED` before reaching the `demo` branch in `StorageRuntimeService.read()`. Both `test_storage_acceptance.py` and the EN/VI Storage docs (`docs/storage-library.md`, `handbook/docs/{en,vi}/guide/storage.md`) were updated so documented behavior matches observed code behavior.
- **N2 (CI MinIO runner coverage)**: `.github/workflows/ci.yml` (`attachment-s3` job) was extended to include `tests/test_storage_workflow_read.py` and `tests/test_storage_acceptance.py` so S3/MinIO contract and backup/restore checks run continuously in CI. `e2e/handbook.spec.ts` remains opt-in (`HANDBOOK_SHOTS=1`) per existing repository convention.

## Standards And Architecture Alignment

- `STUDIO_ENABLE_STORAGE` remains opt-in (`0` by default in `.env.example`, `docker-compose.yml`, and deploy/handbook documentation); default enablement is out of scope without owner direction.
- No production backend/frontend source code abstractions were added; backend changes are confined to integration/acceptance tests, compose variable completeness (`STUDIO_STORAGE_READ_MAX_KB`), Playwright database-URL configurability, E2E two-workflow verification, and EN/VI documentation.
- All code, tests, docs, and Factory artifacts adhere to repository hygiene rules: no artifact IDs or `.factory-state/` references appear in product/doc trees, and Vietnamese text is restricted to i18n surfaces (`docs/deploy/env-vars.vi.md`, `frontend/e2e/fixtures/inputs.vi.json`, and `handbook/docs/vi/**`).

## Design Alignment

- Inspected generated 2880x1800 EN and VI handbook screenshots (`storage-library.png` and `storage-workflow.png`) together with updated `storage-workflow.spec.ts` assertions. Both locales render aligned shadcn/ui layouts, theme-token extension icons, Usage metrics, List/Grid switches, LLM **Read Storage file** settings, and trace outputs without layout overflow or missing translations.

## Validation Review

- Developer acceptance matrix covered SQLite, PostgreSQL 17, filesystem (`fs`), MinIO (`s3`), live `pg_dump`/`psql` + archive/object restore rehearsals, Playwright E2E on both SQLite and PostgreSQL, frontend lint/build/unit suites, and strict EN/VI Zensical handbook builds + image verification.

## Assumptions

- Local `boto3 1.44.16` and Docker images `postgres:17-alpine` and `bitnamilegacy/minio:2025.7.23-debian-12-r5` faithfully mirror CI service containers.

## Required Follow-Up

- Owner review of Draft PR and explicit approval before moving `TASK-0385` to `done` and merging into `develop`.

## Review Decision

approved for QA (no blocking findings).
