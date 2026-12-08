# Code Structure and Architecture Standard

## Metadata

- Project: superstep
- Standard Area: Code Structure and Architecture
- Owner: Thái Quí Nguyễn
- Created: 2026-10-25
- Updated: 2026-12-02
- Status: Active

## Purpose

Keep modules cohesive, prevent duplicated cross-cutting logic, enforce clean dependency and runtime boundaries, and maintain uniform structural contracts across sibling surfaces without stifling local feature velocity. Adapted from [the Factory code architecture template](../../.factory/templates/standards/code-architecture-template.md) and grounded in [Backend Architecture](../../docs/backend-architecture.md) and [UI Conventions](../../docs/ui-conventions.md).

## Module And Layer Boundaries

- **Composition roots / entrypoints**: Keep `backend/app/main.py`, `backend/app/api/deps.py`, and frontend page shells (`frontend/src/App.tsx`) focused on wiring dependencies, middleware, and module routes.
- **Interface / transport adapters**: Restrict FastAPI routers (`backend/app/api/routes/*`), CLI handlers (`sdk/python/src/superstep/cli/*`), and UI event glue to input parsing, authorization delegation, and response formatting. Routers call services only — never repositories, ORM models, or raw SQL directly.
- **Domain / application services & engine**: Place business rules, state transitions, and persistence orchestration in `backend/app/services/*`, SQLAlchemy queries in `backend/app/repositories/*`, and LangGraph execution/export logic in `backend/app/engine/*`. `services/*` and `engine/*` must not import FastAPI (`tests/test_layers.py`).
- **Dependency direction**: Strict layered DAG enforced by `backend/tests/test_layers.py`:
  `api` -> `services` / `schemas` -> `repositories` / `engine` / `models` -> `core`.

## File Size And Cohesion Budgets

- **Soft budget (review trigger)**: 400 lines per non-generated source file. Reviewers flag mixed-responsibility files above this threshold for decomposition by domain or capability.
- **Hard budget (enforced)**: `max_file_lines: 600` enforced in `.factory-state/hygiene.yaml` via `factory validate --only hygiene`. Generated artifacts (OpenAPI schemas, Grafana dashboards, seccomp profiles) and existing grandfathered source modules are tracked explicitly in `max_file_lines_skip_paths` and must be shrunk via dedicated refactoring tasks rather than expanding the skip list.

## Canonical Shared Primitives And Reuse Policy

Inspect and reuse canonical shared abstractions before creating local variants:

- **Backend envelope & error normalization**: `backend/app/schemas/envelope.py`, `backend/app/api/error_handlers.py`, and `backend/app/core/errors.py` (`CATALOG`).
- **Frontend API client & localized errors**: `frontend/src/lib/api.ts` (`api()`) and `frontend/src/lib/i18n.ts` (`errorText` / `eventErrors`).
- **Frontend destructive confirmations & templating**: `frontend/src/components/confirm-delete-dialog.tsx` (`useConfirmDelete`) and `frontend/src/components/template-editor.tsx`.
- **Cross-package shared UI primitives**: `packages/react/src/ui/*` re-exported into `frontend/src/components/ui/*` rather than duplicated.
- **Automated guards**: `.factory-state/hygiene.yaml` `forbidden_patterns` blocks `os.getcwd()` / `Path.cwd()` in `backend/app/*`, `process.cwd()` in `browser-worker/src/*` and `packages/*`, and `window.confirm()` in `frontend/src/*` and `packages/*`.

## Runtime Boundaries And Path Resolution

- Separate browser/React-agnostic logic from browser-only or Node/Docker worker runtimes (`packages/react`, `frontend/src`, `browser-worker/src`).
- Resolve all local filesystem, asset, and storage paths from configured root settings in `backend/app/core/config.py` (never assume implicit `cwd`).

## Sibling Surface Contracts And Registry Synchronization

- Sibling screens (`Workflows`, `Datasets`, `Storage`, `Approvals`, `Settings`) must share consistent header shells, navigation parity, footer metadata, and theme-token styling (`docs/ui-conventions.md`).
- Never expose internal storage keys, raw technical identifiers, or stack traces on public API or UI surfaces.
- When adding a feature flag, permission, route, or capability, synchronize `backend/app/core/config.py`, `docker-compose.yml`, `.env.example`, `docs/deploy/env-vars*.md`, `handbook/docs/{en,vi}/reference/configuration.md`, OpenAPI snapshots, and translations together.

## Required Checks

- Backend architecture & envelope: `cd backend && .venv/bin/python -m pytest tests/test_layers.py tests/test_api_envelope.py`
- Frontend checks: `cd frontend && npm run lint && npm test && npm run build`
- Factory hygiene & skills: `factory validate --only hygiene` and `factory skills validate`
