# Task

## Metadata

- Project: superstep
- Task ID: TASK-0377
- Title: Authorize Dataset Relations in Connected operations and workflows
- Status: done
- Owner: Thái Quí Nguyễn
- Created: 2026-11-29
- Updated: 2026-11-29
- Requirement IDs: REQ-0102
- Design IDs: DES-0008
- Architecture IDs: ARCH-0004

## Objective

Read and match Relation identities through Connected and workflow operations. Store links atomically along with permitted row writes and explicit CSV mappings.

## Dependencies

- [Relation storage and authorization](../done/TASK-0375-dataset-relation-storage.md)
- [Relation Studio](../done/TASK-0376-dataset-relation-studio.md)

## Scope

- Extend Connected v1 with opt-in Relation field metadata and an independent read credential for each affected target Dataset. The Connected source and target capabilities resolve on the same server.
- Dataset nodes can read, filter and write authorized Relation identities. Agent reads can project or match identities. Agent Relation writes remain deferred.
- Use sorted locks for link changes. Recheck the workflow grant or target Dataset token and current visibility under locks. Keep targets and links out of identifiers-only outcomes and receipts.
- Explicit CSV mappings may link rows by target ID during import into an existing Relation definition. Use the signed-in caller's target read permission and one atomic import.
- Generated project binding resolution and standalone storage are subsequent plan items.

## Acceptance Criteria

- Existing Connected v1 clients keep working. Relation schema and projection mismatches fail before writes. Target scope, capability and existence failures disclose neither labels nor target data.
- Authorized workflow and Connected source projections return Relation IDs. Link insert, upsert, no-op, unlink, retry and rollback preserve row and data revisions. Write-only outcomes keep their scope.
- Target credential revocation, rotation and workflow grant loss are respected at the write boundary. A target delete and concurrent link creation cannot both commit.
- Authorized CSV uses explicit mapping. Invalid IDs fail the import atomically. Inferred mappings and new Dataset imports cannot create links.
- Studio control labels and errors are localized in English and Vietnamese. Public OpenAPI, the generated TypeScript schema and SDK contracts stay in sync.

## Validation Plan

Exercise the Connected, workflow runtime and CSV cases on SQLite and PostgreSQL, including write receipt replay, denied targets, revocation and rollback. Run backend layer and envelope checks, OpenAPI generation/parity, SDK tests, frontend build/lint, focused UI tests and full CI.

## Related Artifacts

- [Plan](../../artifacts/PLAN-0020-dataset-formulas-and-relations.md)
- [Requirement](../../artifacts/REQ-0102-dataset-formulas-and-relations.md)
- [Design](../../artifacts/DES-0008-dataset-formulas-and-relations.md)
- [Architecture](../../artifacts/ARCH-0004-dataset-formulas-and-relations.md)
- [Review](../../artifacts/REV-0366-TASK-0377-dataset-relation-connected.md)
- [QA](../../artifacts/QA-0366-TASK-0377-dataset-relation-connected.md)
- [Storage decision](../../decisions/DEC-0102-dataset-formula-relation-storage.md)

## Activity Log

- 2026-11-29: The owner requested the next approved task after merging Relation Studio. Use Studio's existing preview flag and the existing capability and receipt boundaries.
- 2026-11-29: Review found no blockers and local acceptance passed. Draft for owner review and CI.
- 2026-11-29: The owner approved merging PR #438 into develop. The reviewed head passed 25 CI checks. Final-head CI gates merge.
