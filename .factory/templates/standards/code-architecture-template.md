# Code Structure and Architecture Standard (Template)

This template defines project-specific engineering conventions for module
structure, reuse, runtime boundaries, and structural consistency. Copy or
adapt it under `.factory-state/standards/` (for example into `coding.md` or
`architecture.md`) and fill in concrete project choices.

## Metadata

- Project:
- Standard Area: Code Structure and Architecture
- Owner:
- Created:
- Updated:
- Status:

## Purpose

Keep modules cohesive, prevent duplicated cross-cutting logic, enforce clean
dependency and runtime boundaries, and maintain uniform structural contracts
across sibling surfaces without stifling local feature velocity.

## Module And Layer Boundaries

- **Composition roots / entrypoints**: Keep top-level application entrypoints
  and routers focused on wiring dependencies, middleware, and module routes.
- **Interface / transport adapters**: Restrict controllers, RPC or CLI
  handlers, and UI event glue to input parsing, authorization delegation, and
  response formatting.
- **Domain / application services**: Place business rules, state transitions,
  persistence coordination, and external I/O in focused domain services or
  use-cases.
- **Dependency direction**: Domain and shared utility layers must not import
  from transport, presentation, or concrete storage implementation modules.

## File Size And Cohesion Budgets

- **Soft budget (review trigger)**: Specify target maximum lines per source file
  before considering decomposition by domain or capability.
- **Hard budget (enforced)**: Optionally enforce via `max_file_lines` and
  `max_file_lines_skip_paths` in `.factory-state/hygiene.yaml` so
  `factory validate --only hygiene` catches oversized non-generated files.

## Canonical Shared Primitives And Reuse Policy

List the canonical shared abstractions contributors must inspect and reuse
before writing new variants:

- Transport / API client and error normalization:
- Surface / layout shell and shared interaction primitives:
- Input validation, formatting, and domain calculation helpers:
- Cross-package shared modules (when logic appears in 2+ packages/services):
- Optional automated guards: Configure `forbidden_patterns` in
  `.factory-state/hygiene.yaml` to block known anti-patterns or bypassed
  primitives.

## Runtime Boundaries And Path Resolution

- Separate platform-agnostic logic from runtime-, OS-, or filesystem-specific
  code via dedicated subpaths or adapters so runtime-only dependencies do not
  leak into incompatible build targets.
- Resolve all local filesystem, asset, and storage paths from an explicit
  configured root contract rather than assuming the process working directory
  (`cwd`).

## Sibling Surface Contracts And Registry Synchronization

- Sibling screens, endpoints, or commands must share one structural contract
  (shell layout, heading/navigation naming parity, error envelope, and default
  interactions).
- Do not expose internal keys, raw technical identifiers, debug fields, or
  placeholder tables/scaffolding on user-facing or public interfaces unless
  explicitly specified.
- When adding a route, permission, or resource, update linked registries,
  authorization defaults, seeds/migrations, and schemas together with regression
  tests.

## Required Checks

- All project verification commands (`format`, `lint`, `typecheck`, `test`,
  `build`).
- `factory validate` (including `--only hygiene`).

## Exceptions

- Approved exceptions must be recorded in `.factory-state/decisions/` with
  rationale and revisit conditions.

## Assumptions

- Document structural and runtime boundary assumptions here.

## Open Questions

- Track unresolved architectural standard questions here.
