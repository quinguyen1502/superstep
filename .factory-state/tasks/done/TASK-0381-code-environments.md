# Managed Code environments

## Metadata

- Project: superstep
- Task ID: TASK-0381
- Status: done
- Owner: project owner
- Requirement IDs: REQ-0104

## Objective

Deliver the admin build and Code node selection workflow for immutable Docker environments.

## Scope

- Version catalog, Docker build, localized Settings card, Code node picker and test/run integration.
- Keep old versions available. Exports report when a node requires a Studio-only environment.

## Inputs

- Existing Code runtime and editor, admin role, Docker sandbox.

## Related Artifacts

- Requirements: .factory-state/artifacts/REQ-0104-code-dependencies.md

## Expected Outputs

- Persistence migration, registry build and runtime binding, admin and editor UI, deployment documentation and regression evidence.

## Dependencies

- Docker daemon shared by the API and run workers when the feature is enabled.

## Acceptance Criteria

- Only admins can build environments. Failed and interrupted builds do not affect the availability of prior ready versions.
- An exact environment version supplies dependencies to both editor tests and workflow runs under the existing Docker isolation.
- Python and TypeScript builds preserve resolved dependency metadata. The default Code node behavior continues to work.

## Validation Plan

- Run backend layer, envelope, migration, Code node and export regression checks.
- Build actual Python and TypeScript images and execute imports with no runtime network.
- Run frontend tests, lint and build. Verify picker and Settings states in light and dark themes.

## Assumptions

- The owner's implementation request accepts the previously discussed Docker MVP.
- Registration and execution share a single Docker daemon. Build inputs come from trusted admins.

## Activity Log

- Owner authorized implementation of the discussed feature.
- Owner requested separate Environment and Code labels and TypeScript support. Validated both languages end to end on Docker and updated the existing PR.

- Owner approved merging PR #442 into develop after the final CI checks pass.

## Evidence

- Review: [REV-0370](../../artifacts/REV-0370-TASK-0381-code-environments.md)
- QA: [QA-0370](../../artifacts/QA-0370-TASK-0381-code-environments.md)
- The feature is opt-in under the Docker runtime. The approved PR carries this lifecycle update.
