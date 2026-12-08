# Task

## Metadata

- Project: superstep
- Task ID: TASK-0386
- Title: Sync vendored Factory framework to f367805 and adopt standards/hygiene guards
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-02
- Updated: 2026-12-02
- Priority: P1
- Size: S
- Architecture IDs: DEC-0104

## Objective

Update `.factory/` to upstream `quinguyen1502/sw-ai-factory` commit `f367805` (incorporating `e0ff6fc` production release branch support and `f367805` architecture conventions, `audit-architecture` skill, and opt-in hygiene guards), apply skills across configured tools, configure `production_branch: main`, populate `.factory-state/standards/coding.md` and `.factory-state/standards/architecture.md`, and enable `max_file_lines` and `forbidden_patterns` guards in `.factory-state/hygiene.yaml` without modifying product code.

## Upstream

- Repository: `quinguyen1502/sw-ai-factory`
- Previous vendored commit: `cd2e3f5`
- Synced commits: `e0ff6fc`, `f367805` (tip `f367805`)

## Acceptance Criteria

- Vendored `.factory/` files match `quinguyen1502/sw-ai-factory@f367805` (excluding upstream repo CI workflow and upstream-specific `test_hygiene.py` / `test_skills.py`, matching copy-mode vendoring).
- `factory skills apply` and `factory skills validate` succeed across all enabled tools (`codex`, `cursor`, `claude-code`, `grok`), installing `audit-architecture` and updating `cleanup-branches` and `task-review`.
- `.factory-state/factory.yaml` declares `production_branch: main` and passes `load_config`.
- `.factory-state/standards/coding.md` and `.factory-state/standards/architecture.md` replace `Unknown` placeholders with active Superstep standards.
- `.factory-state/hygiene.yaml` enables `max_file_lines: 600` (with explicit skip paths for existing 24 >600-line files) and `forbidden_patterns` (`cwd` and `window.confirm`), and `factory validate --only hygiene` passes cleanly.
- No product code (`backend/`, `frontend/`, `docs/`, `CHANGELOG.md`) is modified in this PR.

## Validation Plan

- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory skills validate`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`
- `PYTHONPATH="$PWD/.factory/cli" "$PWD/backend/.venv/bin/python" -m unittest discover -s .factory/tests -p "test_*.py"`
- Config load verification for `integration_branch == 'develop'` and `production_branch == 'main'`
- `git status -sb` confirming only `.factory/`, `.factory-state/`, and generated skill directories are modified

## Related Artifacts

- Decision: `.factory-state/decisions/DEC-0104-factory-sync-and-hygiene-guards.md`
- Review: `.factory-state/artifacts/REV-0375-TASK-0386-factory-sync-and-standards.md`
- QA: `.factory-state/artifacts/QA-0375-TASK-0386-factory-sync-and-standards.md`
- Previous sync: `.factory-state/tasks/done/TASK-0281-factory-hygiene-sync.md`

## Activity Log

- 2026-12-02: Owner requested syncing `.factory/` to latest upstream and approved the phased PR rollout.
- 2026-12-02: Applied upstream diff (`cd2e3f5..f367805`) to `.factory/`, ran `factory skills apply`, configured `production_branch: main`, updated `hygiene.yaml` and `standards/{coding,architecture}.md`, recorded `DEC-0104`, `REV-0375`, and `QA-0375`, and validated cleanly.
- 2026-12-02: Owner approved merging PR #447 into develop; moved task to done on the same PR.
