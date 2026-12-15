# QA Report

## Metadata

- Project: superstep
- QA ID: QA-0390
- Task ID: TASK-0401
- QA Owner: AI Software Factory (advisory; owner authorized 0.1.0 release preparation)
- Created: 2026-12-15
- Updated: 2026-12-15
- Outcome: pass with documented waiver

## Validation Scope

Release preparation and packaging validation for `@superstep/react-native` `0.1.0` on `factory/task-0401-release-react-native-0-1-0` against `origin/develop` (`09c65bde`).

## Acceptance Criteria Coverage

- Criterion: Align `@superstep/sdk` peer range (`^0.2.0 || ^0.3.0 || ^0.4.0 || ^0.5.0`), bundle `LICENSE`, and sync README/lockfiles without breaking `npm ci`.
  - Result: pass
  - Evidence: `packages/react-native/package.json`, `packages/react-native/LICENSE`, `packages/react-native/README.md`, `packages/react-native/package-lock.json`, `examples/react-native/package-lock.json`, and `packages/react-native/test/package.test.ts` updated; `npm ci` in `packages/react-native` installed 592 packages with exit 0.
- Criterion: Pass `@superstep/sdk` build plus `@superstep/react-native` typecheck, Jest unit/component suite, build, and `npm pack --dry-run`.
  - Result: pass
  - Evidence: `npm run build --workspace=@superstep/sdk` passed; `packages/react-native` `npm run typecheck`, `npm test -- --watchman=false` (4 suites, 12 tests passed), `npm run build` (`tsc -p tsconfig.build.json`), and `npm pack --dry-run --cache /tmp/npm-cache` (`superstep-react-native-0.1.0.tgz`, 34 files: `LICENSE`, `README.md`, `package.json`, `dist/*`, `src/*`, 18.0 kB packed / 73.7 kB unpacked) all passed.
- Criterion: Keep root workspace checks and Factory hygiene/ID gates clean.
  - Result: pass
  - Evidence: `npm run lint && npm test` passed (`frontend` 45 files / 201 tests, `@superstep/react` 3 files / 22 tests, `@superstep/sdk` 9 files / 118 tests); `factory validate --only hygiene` and `factory ids check --ref origin/develop` executed below.
- Criterion: Manual device checklist (`examples/react-native/MANUAL.md`) with iOS simulator and Android emulator screenshots.
  - Result: waived for `0.1.0` (owner-approved residual gap)
  - Evidence: Owner explicitly approved waiving the manual simulator/emulator screenshot gate for the `0.1.0` npm release (`TASK-0401`). Local environment lacks an Android emulator binary and cannot reach `CoreSimulatorService` inside the sandbox.

## Checks Performed

| Check | Outcome | Observed Evidence |
|---|---|---|
| `git tag -l 'sdk-rn-v0.1.0'` | Passed | Empty output (tag not yet created) |
| `npm run build --workspace=@superstep/sdk` | Passed | Built `@superstep/sdk` `0.5.0` ESM + CJS outputs |
| Lockfile JSON parse (`packages/react-native` & `examples/react-native`) | Passed | Both `package-lock.json` files parsed cleanly |
| `packages/react-native`: `npm ci` | Passed | Added 592 packages cleanly against `package-lock.json` |
| `packages/react-native`: `npm run typecheck` | Passed | `tsc -p tsconfig.json --noEmit` exited 0 |
| `packages/react-native`: `npm test -- --watchman=false` | Passed | 4 suites passed, 12 tests passed (`markdown`, `question-card`, `package`, `chat`) |
| `packages/react-native`: `npm run build` | Passed | `tsc -p tsconfig.build.json` exited 0 |
| `packages/react-native`: `npm pack --dry-run --cache /tmp/npm-cache` | Passed | `superstep-react-native-0.1.0.tgz`, 34 files, 18.0 kB packed / 73.7 kB unpacked |
| Root `npm run lint` | Passed | `oxlint` + `check-ui-classes.mjs --strict` exited 0 |
| Root `npm test` | Passed | `frontend` 45/201, `@superstep/react` 3/22, `@superstep/sdk` 9/118 |
| `factory validate --only hygiene` | Passed | Project validation passed (`exit 0`) |
| `factory ids check --ref origin/develop` | Passed | Artifact IDs are unique (`working tree + origin/develop`, next `TASK-0402`) |

## Gaps And Residual Risk

- **Waived gap**: Manual iOS simulator and Android emulator end-to-end verification (`examples/react-native/MANUAL.md`) was not executed prior to `0.1.0` publication, as explicitly waived by the owner. Device-specific runtime behavior in Expo (e.g., loopback networking, cookie/token flow, native document picker integration) remains covered by fake-fetch/fake-WebSocket unit tests rather than live device screenshots.
- **Mitigation**: Automated unit tests cover `Chat`, `Composer`, `MessageList`, `QuestionCard`, `markdown`, and `package.test.ts` boundary checks, and GitHub Actions runs both the `react-native` CI job and `.github/workflows/sdk-publish.yml` (`npm ci && npm test && npm run build && npm pack --dry-run`) before publishing to npm.

## QA Decision

pass with documented waiver
