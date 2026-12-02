# Coding Standards

- Project: superstep
- Standard Area: Coding Standards
- Owner: Thái Quí Nguyễn
- Updated: 2026-12-02
- Status: Active

## References

- [AGENTS.md](../../AGENTS.md)
- [Factory Conventions](../../.factory/docs/conventions.md) (`Code Comments`, `Code Structure And Architecture`, `Repository Hygiene`)
- [Backend Architecture](../../docs/backend-architecture.md)
- [API Errors](../../docs/api-errors.md)
- [UI Conventions](../../docs/ui-conventions.md)
- [Vietnamese Glossary](../../frontend/src/locales/vi-glossary.md)

## Core Principles

- Apply **DRY, SOLID, KISS**: one source of truth per concern, minimal cohesive abstractions, no speculative wrapper layers.
- Write concise docstrings and comments that explain the code and non-obvious invariants, never session history or artifact IDs.
- Keep all repository code, tests, docs, commit messages, PR text, and artifacts in English. Vietnamese text is restricted to i18n surfaces (`frontend/src/locales/vi.json`, `frontend/e2e/fixtures/inputs.vi.json`, `README.vi.md`, `docs/deploy/*.vi.md`, `handbook/docs/vi/**`).

## Backend Rules

- Return plain data from routers; wrap responses uniformly via `schemas/envelope.py` and handle errors centrally in `api/error_handlers.py` (no per-route try/except or hand-built error JSON).
- Define error codes once in `backend/app/core/errors.py` (`CATALOG`), and keep them synchronized with `docs/api-errors.md` and `frontend/src/locales/{en,vi}.json` (`errors.<CODE>`), enforced by `tests/test_api_envelope.py`.
- Never use raw SQL in application code; use SQLAlchemy 2.0 typed models and Alembic migrations for schema changes.

## Frontend Rules

- Call the backend only through `frontend/src/lib/api.ts` (`api()`), and display API errors via `errorText` / `eventErrors` (`frontend/src/lib/i18n.ts`).
- Put every UI string in both `frontend/src/locales/en.json` and `frontend/src/locales/vi.json` with identical keys (no literal UI text in components); follow `frontend/src/locales/vi-glossary.md`.
- Build UI only with shadcn/ui components and theme tokens (`docs/ui-conventions.md`); no hard-coded colours.
- Route all delete, remove, revoke, and unlink confirmations through `ConfirmDeleteDialog` / `useConfirmDelete` (`window.confirm` is forbidden by `.factory-state/hygiene.yaml`).

## Hygiene Guardrails

- `.factory-state/hygiene.yaml` enforces `max_file_lines: 600` (with tracked `max_file_lines_skip_paths` for generated files and grandfathered modules) and `forbidden_patterns` (`os.getcwd`/`Path.cwd` in `backend/app`, `process.cwd` in `browser-worker/src` & `packages`, `window.confirm` in `frontend/src` & `packages`).
