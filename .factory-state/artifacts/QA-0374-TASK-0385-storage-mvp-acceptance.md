# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0374
- Task ID: TASK-0385
- QA Owner: Codex Acceptance Verification Agent
- Created: 2026-12-01
- Updated: 2026-12-02
- Outcome: passed to done

## Validation Scope

End-to-end acceptance of Private Storage across SQLite, PostgreSQL 17, filesystem (`fs`), and S3-compatible (`s3` on MinIO) backends, covering:

- Collection creation, upload, two-workflow file reuse (static file picker + dynamic state string input), content-derived LLM output, and redaction of file content from state, checkpoints, and run trace events
- Grant/membership revocation denial, disablement (`STUDIO_ENABLE_STORAGE=0`) preserving metadata/bytes, and chat attachment lifecycle independence (`STUDIO_ATTACHMENT_STORAGE=fs`)
- Disposable filesystem and S3 backup/restore rehearsals (both in `pytest` on SQLite & PostgreSQL and via live `pg_dump`/`psql` + `uvicorn` instances)
- Playwright UI E2E on SQLite and PostgreSQL across EN/VI, light/dark, and desktop/mobile
- Strict EN/VI Zensical handbook builds, parity tree diff, and image verification

## Exact Supported Execution Scope & Bounds

- **Supported runs**: Interactive Studio runs (`ui`) and Studio workflow test runs (`test`), plus subgraphs when the child workflow holds its own valid collection grant and owner/team scope.
- **Excluded triggers & runtimes**: API/webhook triggers (`api`), scheduled runs (`schedule`), Studio/public/channel chat runs (`chat`) failing with `STORAGE_TRIGGER_UNAVAILABLE`; demo mode (`STUDIO_DEMO_MODE=true`) failing with `STORAGE_DISABLED`; unsaved ad-hoc workflow runs (`STORAGE_GRANT_DENIED`); Code sandboxes (Python/TypeScript Tool nodes have no Storage credentials, network access, or mounts); generated Python/TypeScript workflow exports (`STORAGE_EXPORT_UNAVAILABLE`).
- **Default bounds**: 10 MiB max upload (`STUDIO_STORAGE_MAX_FILE_MB`), 512 MiB and 1,000 files per collection (`STUDIO_STORAGE_MAX_COLLECTION_MB`, `STUDIO_STORAGE_MAX_COLLECTION_FILES`), and 64 KiB of UTF-8 `.txt` or `.csv` per LLM call (`STUDIO_STORAGE_READ_MAX_KB`). Feature remains off by default (`STUDIO_ENABLE_STORAGE=0`).

## Acceptance Criteria Coverage

- Criterion: Upload a file, reuse it in two workflows, verify content-derived outputs, deny access after revocation, then recover metadata and bytes and run again.
  - Result: Pass
  - Evidence: `backend/tests/test_storage_acceptance.py` (`test_storage_mvp_acceptance_and_fs_backup_restore` and `test_storage_mvp_acceptance_and_s3_backup_restore` passed on SQLite and PostgreSQL); `frontend/e2e/storage-workflow.spec.ts` passed 2x (SQLite & PostgreSQL); live `pg_dump`/`psql` + `uvicorn` rehearsals printed `REHEARSAL_OK mode=fs pg_dump_bytes=105399` and `REHEARSAL_OK mode=s3 pg_dump_bytes=105398`.
- Criterion: Verify authorization, redaction, disablement, upgrades/downgrades, and preservation of the existing chat attachment lifecycle.
  - Result: Pass
  - Evidence: 57/57 backend tests passed (`test_storage_library.py`, `test_storage_workflow_read.py`, `test_storage_acceptance.py`, `test_attachment_store_s3.py`, `test_attachment_storage.py`, `test_layers.py`, `test_api_envelope.py`, `test_db_postgres.py`), including migration upgrade/downgrade guards, `STUDIO_ENABLE_STORAGE=0` preservation, DB-only vs missing-bytes `STORAGE_FILE_NOT_FOUND`, path-change `STORAGE_BACKEND_UNAVAILABLE`, and chat attachment sentinel preservation.
- Criterion: Record UI evidence and update English and Vietnamese handbook pages with strict builds passing.
  - Result: Pass
  - Evidence: `handbook/docs/en/guide/storage.md`, `handbook/docs/vi/guide/storage.md`, lockstep nav/config/nodes/CLI handbook cross-links, `handbook/docs/{en,vi}/images/storage-{library,workflow}.png` captured via `HANDBOOK_SHOTS=1` (`2 passed`) and visually inspected; `zensical build && zensical build -f mkdocs.vi.yml` exited `0` (`No issues found`) and `check_images.py site` output `all images found`.

## UX And Accessibility Coverage

- Criterion: Storage List/Grid views, Upload Dialog with retry recovery, bounded CSV Preview Dialog, Workflow access tab, and Editor LLM settings across EN/VI, light/dark, desktop (1440x900) and mobile (390x844).
  - Result: Pass
  - Evidence: `frontend/e2e/storage.spec.ts` and `frontend/e2e/storage-workflow.spec.ts` passed on SQLite (`4 passed (43.9s)`) and PostgreSQL 17 (`4 passed (46.9s)`), asserting zero horizontal overflow on mobile (`scrollWidth === 390`), keyboard dialog interactions, alignment checks, and localized EN/VI error banners. Handbook screenshots visually inspected at `2880x1800` in both EN and VI.

## Checks Performed

- Backend Storage, PostgreSQL, S3/MinIO & Architecture Suite (against `postgres:17-alpine` + `bitnamilegacy/minio:2025.7.23-debian-12-r5`):
  - `cd backend && TEST_DATABASE_URL=postgresql://studio:studio@127.0.0.1:15432/studio STUDIO_TEST_S3_ENDPOINT=http://127.0.0.1:19000 STUDIO_TEST_S3_BUCKET=superstep-accept STUDIO_TEST_S3_ACCESS_KEY_ID=minio-accept STUDIO_TEST_S3_SECRET_ACCESS_KEY=minio-accept-pass .venv/bin/python -m pytest -v tests/test_storage_library.py tests/test_storage_workflow_read.py tests/test_storage_acceptance.py tests/test_attachment_store_s3.py tests/test_attachment_storage.py tests/test_layers.py tests/test_api_envelope.py tests/test_db_postgres.py` -> **57 passed, 0 failed, 0 skipped**.
- Live operator `pg_dump` / `psql` + `uvicorn` recovery rehearsals:
  - `fs` deployment: `pg_dump` (105,399 bytes) + `tar` archive restore -> download `200 OK` + static & dynamic workflow runs succeeded.
  - `s3` deployment: `pg_dump` (105,398 bytes) + MinIO `<prefix>/storage-library/` restore -> download `200 OK` + static & dynamic workflow runs succeeded.
- Frontend E2E & Handbook screenshot capture (`PW_CHROME` headless Chromium):
  - `cd frontend && HANDBOOK_SHOTS=1 PW_CHROME=... npx playwright test e2e/handbook.spec.ts -g "storage"` -> **2 passed**.
  - `cd frontend && PW_CHROME=... npx playwright test e2e/storage.spec.ts e2e/storage-workflow.spec.ts` (SQLite) -> **4 passed**.
  - `cd frontend && E2E_DATABASE_URL=postgresql://studio:studio@127.0.0.1:15432/superstep_e2e_pg PW_CHROME=... npx playwright test e2e/storage.spec.ts e2e/storage-workflow.spec.ts` (PostgreSQL 17) -> **4 passed**.
- Frontend Lint, Build & Unit Tests:
  - `npm run lint && npm run build && npm test` -> exit `0`; re-run `npm run lint && npm test` after final `handbook.spec.ts` edit -> exit `0` (all workspaces clean, SDK 9 files / 118 tests, frontend 44 files passed).
- Handbook Strict Build & Parity Check:
  - `diff` between `handbook/docs/en` and `handbook/docs/vi` markdown file trees -> empty diff (exact parity).
  - `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site` -> **No issues found** on both builds, **all images found**.

## Defects

- None remaining.

## Gaps Or Untested Areas

- Remote GitHub Actions checks (`.github/workflows/ci.yml` and `.github/workflows/handbook.yml`) will execute upon opening the Draft PR.
- `superstep backup` / `superstep restore` CLI archive commands continue to manage only Chat attachments (`STUDIO_ATTACHMENT_STORAGE`); Private Storage uses the documented operator backup/restore procedure alongside the database.

## Residual Risk

- `STUDIO_ENABLE_STORAGE` remains `0` by default; enabling it in live deployments requires provisioning shared persistent storage (`STUDIO_STORAGE_FS_PATH` across `api` and `worker` or private S3 bucket/prefix) and configuring paired database + object backups.

## Assumptions

- Disposable `postgres:17-alpine` and MinIO containers accurately represent supported PostgreSQL and S3-compatible operator deployments.

## Required Follow-Up

- Owner approved PR #446 on 2026-12-02 after all 25 CI checks passed on `61410219` (0 failing, 2 skipped); awaiting explicit owner merge instruction after final-head CI runs.

## QA Decision

passed to done (all acceptance criteria verified; awaiting explicit owner merge approval before transitioning `TASK-0385` to `done`).
