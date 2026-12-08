# Review

## Metadata

- Project: superstep
- Review ID: REV-0383
- Task: `.factory-state/tasks/done/TASK-0394-docs-and-promo-v0-15.md`
- Reviewer: AI Software Factory Review
- Outcome: Approved (no blocking findings)
- Date: 2026-12-08

## Scope Reviewed

- `CHANGELOG.md` (`## 0.15.0 (2026-12-08)` aligned with `main`).
- `README.md` and `README.vi.md` (`v0.15.0` feature parity, screenshot grid, CLI install quickstart, handbook table, `packages/react/`).
- `handbook/docs/{en,vi}/index.md`, `handbook/docs/{en,vi}/{start,guide,run,operate,reference}/index.md`, `handbook/mkdocs.yml`, `handbook/mkdocs.vi.yml`, `handbook/docs/{en,vi}/guide/python-export.md`.
- Refreshed UI screenshots in `handbook/docs/{en,vi}/images/` and `docs/screenshots/readme-datasets.png`.
- Expanded Chapter 6 quickstart/intro video pipeline (`frontend/e2e/quickstart.spec.ts`, `scripts/promo/video.html`, `scripts/promo/music.mjs`, `scripts/promo/locales/{en,vi}.json`, `scripts/promo/README.md`) and rendered `handbook/docs/{en,vi}/assets/video/studio-intro-{en,vi}.{mp4,jpg}`.

## Findings

### Blocking

- None.

### Non-Blocking

- Pre-existing timing/reference mismatch in `scripts/promo/video.html` line 182 (`mid('llm-selected', 'prompt')` vs `mid('llm-prompt', 'prompt')`) was identified and fixed cleanly so `render.mjs` loads every frame and renders without runtime exceptions.
- All modified text/code files comply cleanly with `.factory-state/hygiene.yaml` (`quickstart.spec.ts` 304 lines, `video.html` 364 lines, `music.mjs` 165 lines — all well below 600 lines, and zero `TASK-*` references or unisolated Vietnamese literals outside i18n surfaces).
