# Task

## Metadata

- Project: superstep
- Task ID: TASK-0401
- Title: Prepare @superstep/react-native 0.1.0 release
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-12-15
- Updated: 2026-12-15
- Requirement IDs: REQ-0082
- Architecture IDs: DEC-0080
- Phase: Phase 4 (PLAN-0002)
- Priority: P1
- Size: S

## Objective

Prepare, validate, and publish `@superstep/react-native` `0.1.0` to npm via `sdk-rn-v0.1.0` after fixing `peerDependencies` compatibility with `@superstep/sdk` `0.5.0` and bundling `LICENSE`.

## Dependencies

- Initial `@superstep/react-native` package implementation merged on `develop` (`TASK-0227`, `REV-0264`, `QA-0264`).
- Owner explicitly authorized preparing and publishing `0.1.0` on npm while waiving the manual iOS simulator and Android emulator screenshot checklist (`examples/react-native/MANUAL.md`) for `0.1.0` and documenting that open gap in QA.

## Acceptance Criteria

- Expand `peerDependencies["@superstep/sdk"]` in `packages/react-native/package.json` and `packages/react-native/README.md` from `"^0.2.0"` to `"^0.2.0 || ^0.3.0 || ^0.4.0 || ^0.5.0"` (matching `@superstep/react`).
- Copy root `LICENSE` into `packages/react-native/LICENSE` and include `"LICENSE"` in `packages/react-native/package.json` `"files"`.
- Keep `packages/react-native/package-lock.json` and `examples/react-native/package-lock.json` aligned with the updated peer range and `../../sdk/typescript` version `0.5.0`.
- Update `CHANGELOG.md` under `## Unreleased` (zero Factory artifact IDs) and update `roadmap.md` (`React Native package` section) noting the `TASK-0401` release preparation and owner-waived device screenshots for `0.1.0`.
- Verify locally: `npm run build --workspace=@superstep/sdk`, `packages/react-native` `npm ci`, `npm run typecheck`, `npm test`, `npm run build`, `npm pack --dry-run`, root `npm run lint && npm test`, Factory hygiene, and Factory ID checks.
- Open a single-commit Ready PR against `develop` and verify all GitHub Actions CI checks pass.

## Validation Plan

- `git tag -l 'sdk-rn-v0.1.0'`
- `npm run build --workspace=@superstep/sdk`
- `cd packages/react-native && npm ci && npm run typecheck && npm test && npm run build && npm pack --dry-run --cache /tmp/npm-cache`
- `npm run lint && npm test`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory validate --only hygiene`
- `PATH="$PWD/backend/.venv/bin:$PATH" .factory/bin/factory ids check --ref origin/develop`

## Related Artifacts

- `.factory-state/artifacts/REQ-0082-chat-sdk-toolkit.md`
- `.factory-state/artifacts/PLAN-0002-chat-sdk-toolkit.md`
- `.factory-state/tasks/done/TASK-0227-react-native-package.md`
- `.factory-state/artifacts/REV-0264-TASK-0227-react-native-package.md`
- `.factory-state/artifacts/QA-0264-TASK-0227-react-native-package.md`
- `.factory-state/artifacts/REV-0390-TASK-0401-release-react-native-0-1-0.md`
- `.factory-state/artifacts/QA-0390-TASK-0401-release-react-native-0-1-0.md`

## Activity Log

- 2026-12-15: Created task `TASK-0401` after owner authorized preparing and releasing `@superstep/react-native` `0.1.0` with the simulator screenshot checklist waived and transparently recorded in QA.
- 2026-12-15: Updated `packages/react-native/package.json`, `LICENSE`, `README.md`, `test/package.test.ts`, lockfiles (`packages/react-native/package-lock.json`, `examples/react-native/package-lock.json`), `CHANGELOG.md`, and `roadmap.md`. Passed local `@superstep/sdk` build, `packages/react-native` `npm ci`, `typecheck`, Jest (`4/4` suites, `12/12` tests), `build`, `npm pack --dry-run` (`superstep-react-native-0.1.0.tgz`, 34 files, 18.0 kB), and root `npm run lint && npm test` (`frontend` 45/201, `@superstep/react` 3/22, `@superstep/sdk` 9/118). Recorded `REV-0390` and `QA-0390` (with owner-waived simulator gap documented) and moved `TASK-0401` to `done`.
