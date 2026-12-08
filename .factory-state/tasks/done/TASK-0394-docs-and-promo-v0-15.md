# Task

## Metadata

- Project: superstep
- Task ID: TASK-0394
- Title: Update README, Handbook indexes, screenshots, and intro video for v0.15.0
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-08
- Updated: 2026-12-08
- Priority: P2
- Size: M

## Objective

Synchronize `README.md`, `README.vi.md`, `CHANGELOG.md` (`develop` release date), Handbook landing/section index pages (EN & VI), Handbook/README screenshots (with the unified `v0.15.0` Studio header), and the expanded quickstart/intro video (`scripts/promo/`, Chapter 6 expanded with Python/TypeScript export, Datasets, Private Storage, and Usage & observability) for `v0.15.0`.

## Dependencies

- `v0.15.0` release preparation (`TASK-0393`) and export engine decomposition (`TASK-0392`) are merged into `develop`, and `v0.15.0` is published on `main`.
- Merge into `develop` requires explicit owner approval and passing CI checks.

## Acceptance Criteria

- Update `CHANGELOG.md` on `develop` from `## 0.15.0 (release candidate)` to `## 0.15.0 (2026-12-08)`.
- Update `README.md` for `v0.15.0` (Dataset formulas/relations/live sync/sharing/SDKs, Private Storage library, versioned Code node environments, Browser tools, `@superstep/react` chat toolkit & programmable widget, Python/TypeScript export, Documentation/Development tables).
- Synchronize `README.vi.md` completely with `README.md` in natural Vietnamese, including updated screenshot slots (`chat-tab.png`, `datasets-grid.png`, `settings-usage.png`), CLI install quickstart, feature list, documentation table, and `packages/react/`.
- Synchronize `handbook/docs/{en,vi}/index.md`, `handbook/docs/{en,vi}/{start,guide,run,operate,reference}/index.md`, `handbook/mkdocs{,.vi}.yml` export label, and `handbook/docs/{en,vi}/guide/python-export.md` H1 while preserving all `.md` paths and EN/VI page parity.
- Refresh Handbook & README screenshots using Playwright (`dataset-handbook` and `handbook` specs) so unified `v0.15.0` Studio headers appear cleanly, and update `docs/screenshots/readme-datasets.png`.
- Expand Chapter 6 in `frontend/e2e/quickstart.spec.ts`, `frontend/e2e/fixtures/inputs.vi.json`, `scripts/promo/video.html`, `scripts/promo/music.mjs`, `scripts/promo/locales/{en,vi}.json`, and `scripts/promo/README.md` to showcase TypeScript/Python export, Datasets, Private Storage, and Usage & observability; re-capture frames and render both `studio-intro-{en,vi}.{mp4,jpg}`.
- Pass `zensical build` (EN & VI), `check_images.py`, `npm run lint`, `npx tsc -b`, `factory validate --only hygiene`, and `factory ids check --ref origin/develop`.

## Validation Plan

- `diff <(cd handbook/docs/en && find . -name '*.md' | sort) <(cd handbook/docs/vi && find . -name '*.md' | sort)`
- `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site`
- `PATH="/usr/local/bin:/opt/homebrew/bin:$PATH" npm run lint`
- `cd frontend && PATH="/usr/local/bin:/opt/homebrew/bin:$PATH" npx tsc -b`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`
- Visual inspection of refreshed screenshots, promo stills, posters, and `ffprobe` inspection of `studio-intro-{en,vi}.mp4`.

## Related Artifacts

- Release task: `.factory-state/tasks/done/TASK-0393-release-0-15-0.md`
- Review: `.factory-state/artifacts/REV-0383-TASK-0394-docs-and-promo-v0-15.md`
- QA: `.factory-state/artifacts/QA-0383-TASK-0394-docs-and-promo-v0-15.md`

## Activity Log

- 2026-12-08: Owner approved updating README, Handbook landing/index pages, `develop` changelog date, refreshed UI screenshots, and expanded Chapter 6 intro video for `v0.15.0`.
- 2026-12-08: Allocated `TASK-0394`, `REV-0383`, `QA-0383` and created branch `factory/task-0394-docs-and-promo-v0-15` from `develop`.
- 2026-12-08: Updated `CHANGELOG.md`, `README.md`, `README.vi.md`, Handbook landing/section indexes (EN & VI), refreshed screenshots (`dataset-handbook`, `handbook`, `quickstart`), expanded & re-rendered `studio-intro-{en,vi}.{mp4,jpg}`, passed Zensical strict build, `check_images.py`, workspace lint, frontend `tsc -b`, Factory hygiene & ID checks, recorded `REV-0383` and `QA-0383`, and moved to `qa/`.
- 2026-12-08: Owner approved merging PR #456 (`TASK-0394`); moved to `done/` on PR #456 for integration into `develop`.
