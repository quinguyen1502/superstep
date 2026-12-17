# Managed Code dependencies

## Metadata

- Project: superstep
- Requirement ID: REQ-0104
- Status: Implemented — Accepted by owner; TASK-0381 done (released in 0.15.0).
- Owner: project owner
- Source: design discussion followed by the owner's instruction to implement

## Desired Behavior

- Admins build reusable, versioned Python and TypeScript environments from exactly pinned public registry packages in Settings. They can see building, ready and failed versions and review the package list.
- Workflow Code editors choose a ready environment version for the node's language, inspect the declared dependencies and copy import examples. The built-in environment remains the default.
- Editor tests and workflow runs use the selected immutable image. Building another version does not affect existing workflows. Missing images or incompatible settings fail explicitly.

## Constraints

- Docker runtime only, opt-in. Use an isolated build with a fixed recipe, no workflow inputs or credentials, binary wheels for Python and no dependency lifecycle scripts for TypeScript. Run with existing network, filesystem and resource restrictions.
- Record transitive resolutions in the Python install report or Deno lockfile. Keep the immutable image on the Docker daemon used by API and workers.
- Existing Docker, subprocess and remote behavior remains available for nodes that use the built-in environment.
- Shared globally, like the built-in packages. The platform operator controls enablement and Docker builder access. Private registries, image distribution, host installs and dependency configuration in exported projects are outside this increment.

## Acceptance Criteria

- An admin can build both languages and inspect failures; other users cannot build. Concurrent requests are bounded.
- Code nodes persist the exact version ID. Tests and runs can import its packages offline, and upgrading the environment does not affect a node until it is changed.
- Unsupported export or runtime operations produce actionable messages. Legacy nodes and workflows work without changes.

## Related Artifacts

- .factory-state/artifacts/REQ-0039-tool-code-mode.md
- .factory-state/artifacts/REQ-0046-typescript-code-mode.md
