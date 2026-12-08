---
name: audit-architecture
description: Audit a project repository for modularity, DRY, KISS, shared primitives, runtime boundaries, and sibling consistency, then propose a phased refactoring plan without modifying code.
---

# Audit Architecture

Perform a read-only architectural and code-quality audit of the repository and produce an actionable, phased refactoring plan. Do not modify implementation files or project artifacts in this skill.

## Inputs

- `AGENTS.md`, `project.md`, and `.factory/docs/conventions.md` (`Code Structure And Architecture`).
- Project standards under `.factory-state/standards/` and optional rules in `.factory-state/hygiene.yaml`.
- Package/workspace manifests, module entrypoints, transport layers, shared packages, and feature surfaces.

## Audit Checklist

1. **Modularity and module size (KISS / SRP)**:
   - Measure largest source files across apps/packages and flag mixed-responsibility files.
   - Check whether application entrypoints/routers and transport adapters (controllers, CLI/RPC handlers, UI event glue) remain thin or embed domain/I/O logic directly.
2. **DRY and canonical primitive reuse**:
   - Identify duplicated cross-cutting mechanisms (transport clients, error mapping, formatting/parsing utilities, surface/layout shells, config loaders).
   - Detect non-trivial logic duplicated across two or more apps, services, or packages that belongs in a shared internal module.
   - Note features that bypass canonical shared abstractions with ad-hoc local variants.
3. **Dependency direction, runtime boundaries, and paths**:
   - Check whether shared packages expose runtime-, OS-, or filesystem-specific imports to incompatible build targets instead of isolating them in dedicated subpaths or adapters.
   - Flag inverted dependencies (domain or shared core importing transport or presentation details).
   - Inspect local filesystem, storage, or asset resolution for implicit reliance on the current working directory (`cwd`).
4. **Sibling surface consistency and registry synchronization**:
   - Compare sibling screens, endpoints, or commands for structural contract drift, navigation-to-title mismatches, internal/debug leaks, or leftover placeholder scaffolding.
   - Check whether routes, authorization defaults, seeds/migrations, and configuration schemas are synchronized across recent capabilities.

## Output

Present a concise, evidence-backed audit report containing:

1. **Summary verdict** by category (Modularity/KISS, DRY/Reuse, Boundaries/Paths, Consistency/Registries).
2. **Prioritized findings** with exact file paths, line counts or observed duplication, impact, and recommended target shape.
3. **Phased refactoring plan** split into small, independently verifiable phases (e.g., Phase 1: extract shared primitives; Phase 2: decompose oversized/coupled modules; Phase 3: unify cross-package boundaries and runtime/path guards), specifying the exact verification commands required after each phase.

## Non-goals

- Do not edit source code, configuration, or factory artifacts.
- Do not invent new product features or change approved business behavior.
- Do not commit, push, or merge branches.
