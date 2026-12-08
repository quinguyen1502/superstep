# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0383
- Task: `.factory-state/tasks/done/TASK-0394-docs-and-promo-v0-15.md`
- Owner: Thái Quí Nguyễn
- Date: 2026-12-08
- Result: Pass

## Acceptance Verification

1. **Changelog, README, and Handbook index parity (`CHANGELOG.md`, `README.md`, `README.vi.md`, `handbook/`)**:
   - Confirmed `CHANGELOG.md` updated to `## 0.15.0 (2026-12-08)` on `develop`.
   - Confirmed `README.md` and `README.vi.md` match on `v0.15.0` features (Datasets formulas/relations/live sync/sharing/SDKs, Private Storage, Browser tools, versioned Code runtimes, `@superstep/react` + widget, Python/TypeScript export) and updated `/vi/` links/screenshots (`chat-tab.png`, `datasets-grid.png`, `settings-usage.png`).
   - Confirmed `diff <(cd handbook/docs/en && find . -name '*.md' | sort) <(cd handbook/docs/vi && find . -name '*.md' | sort)` exited 0 (identical EN/VI page trees).
   - Confirmed `cd handbook && .venv/bin/zensical build && .venv/bin/zensical build -f mkdocs.vi.yml && .venv/bin/python check_images.py site` passed (`No issues found` for both builds, `all images found`, exit 0).
2. **UI Screenshot Refresh (`dataset-handbook`, `handbook`, `readme-datasets.png`)**:
   - `HANDBOOK_SHOTS=1 npm run e2e -- dataset-handbook`: `1 passed (39.2s)`, exit 0; copied `handbook/docs/en/images/datasets-grid.png` to `docs/screenshots/readme-datasets.png`.
   - `HANDBOOK_SHOTS=1 npm run e2e -- handbook -g "capture |usage en"`: built local Docker sandbox images `studio-code:1` and `studio-code-ts:1`, then passed `4 passed (2.8m)`, exit 0.
   - Visually inspected refreshed `handbook/docs/{en,vi}/images/overview.png`, `handbook/docs/en/images/datasets-grid.png`, and `handbook/docs/en/images/settings-usage.png`.
3. **Expanded Intro Video & Posters (`scripts/promo/`, `quickstart.spec.ts`)**:
   - `HANDBOOK_SHOTS=1 npm run e2e -- quickstart`: `2 passed (1.9m)`, exit 0, capturing all baseline + Chapter 6 frames (`code-export`, `datasets`, `storage`, `usage`) and quickstart handbook images in EN & VI.
   - Rendered and visually inspected test stills (`en-083.0`, `en-085.0`, `en-088.0`, `en-091.0`, `en-095.0`, `en-099.0`, `vi-082.0`..`vi-091.0`) — zero caption clipping, crisp camera framing.
   - Rendered full videos and posters (`render.mjs --lang en` and `render.mjs --lang vi`):
     - `handbook/docs/en/assets/video/studio-intro-en.mp4`: `10791278` bytes (~10M), `1920x1080`, `h264` + `aac`, `duration=103.000000s`; poster `studio-intro-en.jpg` `118K` verified visually.
     - `handbook/docs/vi/assets/video/studio-intro-vi.mp4`: `10943059` bytes (~10M), `1920x1080`, `h264` + `aac`, `duration=103.000000s`; poster `studio-intro-vi.jpg` `120K` verified visually.
4. **Lint, Typecheck, Hygiene & Artifact IDs**:
   - `npm run lint`: 0 errors, exit 0 (`ui-class check: no hits`).
   - `cd frontend && npx tsc -b`: exit 0.
   - `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`: `Project validation passed`.
   - `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`: `Artifact IDs are unique (working tree + origin/develop)`.

## Residual Risk

- Non-quickstart / non-dataset sub-pages (e.g., older agent/browser/channel screenshots not part of `capture |usage en`) retain prior captures unless their respective targeted filters (`-g agent`, `-g "workflow tools"`, etc.) are run separately; none block this release documentation update.
