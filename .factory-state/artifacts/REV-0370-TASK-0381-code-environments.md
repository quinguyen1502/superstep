# Review managed Code environments

## Metadata

- Project: superstep
- Review ID: REV-0370
- Task ID: TASK-0381
- Reviewer: Codex
- Updated: 2026-11-29
- Outcome: owner approved merge after CI

## Scope and findings

- Reviewed the generated Docker recipes, admin authorization, version storage, workflow binding, UI and exports against [REQ-0104](REQ-0104-code-dependencies.md).
- The broad suite found two guarded Dataset downgrades could drop the new table before a SQLite transaction began. Revision 0076 now starts the transaction before DDL. Both guards were retested.
- No open blocking findings in the Docker MVP. Untrusted workflow data supplies an opaque version ID. The server resolves a ready version for the language and binds the content-addressed local image. The Docker runner preserves its filesystem, network and resource restrictions.
- The runtime validates against the selected TypeScript package list and frozen cache. On Python, the install report captures resolved wheels and hashes. Both the editor test and runtime resolve the same row.
- The SQLite and PostgreSQL partial unique index serializes the build slot. An interrupted job can expire, and its stale completion cannot update a failed row.
- Owner feedback addressed: the Environment label names the picker and the Code label sits immediately above the editor. Both controls expose their respective accessible names in Python and TypeScript.
- Visual review confirmed named inputs, bounded dialog body, same-size controls, badge contrast, tab placement and theme tokens. The frontend lint and locale checks passed.
- The operating guide documents registry egress, shared image access, backup implications and the limitation on exporting workflows with pinned Studio-only environments.

## Follow-up

- Owner approval is recorded on the task. The final GitHub CI checks gate integration. Shared image distribution and private registries are outside the approved MVP.
