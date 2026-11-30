# Read Storage files in workflows

## Metadata

- Project: superstep
- Task ID: TASK-0384
- Status: todo
- Owner: project owner
- Requirement IDs: REQ-0105
- Design IDs: DES-0010
- Architecture IDs: ARCH-0006

## Objective

Deliver the upload-to-run loop with a reference held in workflow state.

## Scope

- In scope: Authorized file picker and input-field mapping, a bounded reader for the LLM node for UTF-8 text and CSV, collection read grants, and trusted runtime resolution.
- Out of scope: Workflow writes, sandbox filesystem access, public execution, and export bindings.

## Inputs And Related Artifacts

- [Requirement](../../artifacts/REQ-0105-storage-mvp.md)
- [Design](../../artifacts/DES-0010-storage-mvp.md)
- [Architecture](../../artifacts/ARCH-0006-storage-mvp.md)
- [Plan](../../artifacts/PLAN-0022-storage-mvp.md)
- [Attachment storage decision](../../decisions/DEC-0074-attachment-storage.md)

## Expected Outputs And Implementation Notes

Reuse the transient input pattern and authorize actor and workflow grant at read time. Preserve stable file IDs and explicit limits.

## Dependencies

- [TASK-0383](../done/TASK-0383-storage-studio.md)

## Acceptance Criteria

- Two permitted workflows can read the same file; an authorized input reference works. Revoked, deleted, mismatched-scope and unsupported files fail explicitly. State and trace contain no file content.

## Validation Plan

- Run workflow validation and worker tests. Use a deterministic model fixture to prove the intended file reached the consumer. Cover queue and revocation, trace redaction, and database parity.
