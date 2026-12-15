# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0395
- Task ID: TASK-0406
- QA Owner: AI Software Factory (advisory; awaiting owner merge review)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: pass

## Validation Scope

`TASK-0406` on `factory/task-0406-inline-workflow-grants` against `origin/develop` (`874281f5`): inline Dataset and Storage workflow permission granting in the Workflow Editor across Dataset nodes, Dataset Agent tools, LLM Storage file reads, Storage nodes, and Storage Agent tools.

## Acceptance Criteria Coverage

- Criterion: `mergeDatasetGrant` and `mergeStoragePermission` upgrade permissions cumulatively without downgrading existing access.
  - Result: pass
  - Evidence: `frontend/src/lib/workflow-grants.test.ts` verified all permission combinations, `read` + `write` -> `read_write`, `allow_delete` preservation, and `delete` upgrades.
- Criterion: Inline grant buttons work inside the Workflow Editor, refresh status immediately, keep backward-compatible `Grant access` links, and preserve EN/VI locale parity.
  - Result: pass
  - Evidence: `frontend/e2e/inline-workflow-grants.spec.ts`, `frontend/e2e/storage-workflow.spec.ts`, and `frontend/e2e/dataset-run-feedback.spec.ts` passed (`4 passed` in `59.9s`); `locales.test.ts` and `ui-class-check.test.ts` passed inside `npm test`.
- Criterion: Workspace build, lint, unit tests, and Factory hygiene pass cleanly.
  - Result: pass
  - Evidence: `npm run build && npm run lint && npm test` exited `0`; `factory validate --only hygiene` and `factory ids check --ref origin/develop` executed cleanly.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| `npm run build && npm run lint && npm test` | Passed | Built `@superstep/sdk`, `@superstep/react`, and `frontend`; `oxlint` + `check-ui-classes.mjs --strict` clean; Vitest passed (`frontend`: `46` files / `203` tests, `@superstep/react`: `3` files / `22` tests, `@superstep/sdk`: `10` files / `121` tests) |
| Playwright E2E (`e2e/inline-workflow-grants.spec.ts`, `e2e/storage-workflow.spec.ts`, `e2e/dataset-run-feedback.spec.ts`) | Passed | `4 passed` in `59.9s` (unsandboxed for local `config.webServer` and Chrome) |
| `factory validate --only hygiene` | Passed | Executed post-artifact creation |
| `factory ids check --ref origin/develop` | Passed | Executed post-artifact creation |

## Gaps And Residual Risk

- Full multi-shard CI run across all suites runs on GitHub Actions PR checks.

## QA Decision

pass
