# Storage MVP

## Metadata

- Project: superstep
- Requirement ID: REQ-0105
- Status: Implemented — Accepted scope; PLAN-0022 tasks (TASK-0382 to TASK-0385) done (released in 0.15.0).
- Owner: project owner
- Source: The owner confirmed the proposed private file library and workflow read path.

## Objective

A Studio user can upload a file once to a private collection and reuse it as input in authorized workflows. Complete the upload, picker, and successful run loop as one milestone.

## Scope

- Add a top-level Storage destination beside Workflows and Datasets. Users with resource creation rights can create personal or team collections, upload via file picker or drag and drop, list and search metadata, see usage, download files, and delete with confirmation.
- Let an authorized editor persist a selected file ID in a workflow. An eligible authenticated run can also receive a file ID as input. The first workflow consumer reads supported text files and uses the content for that step.
- Show permission and availability errors without revealing inaccessible file names, contents, or metadata. Private collections cover only entitled users and workflows.
- Managed workflow writes, public file links, external storage connectors, public API/SDK support, storage provider configuration UI, and moving existing attachments or artifacts are later scope.

## Acceptance Criteria

1. Two permitted workflows reuse one uploaded file. A run with another authorized file ID can use the designated input. A successful run demonstrates data from the selected file, rather than just showing its name.
2. Authorization covers metadata, listing, logs, download and runtime read. A caller with a guessed ID, revoked membership or revoked workflow grant cannot read the file. Scope is checked at execution time.
3. Saved workflows, state, events and checkpoints carry stable IDs and safe metadata. File bytes and injected content are transient to the selected consumer.
4. An interrupted upload does not become selectable. Missing or deleted files, unsupported types, exceeded limits and unavailable storage produce a recoverable error. Existing chat attachments retain their lifecycle.
5. User flows work with keyboard and on narrow screens. Verify on SQLite and PostgreSQL, on a persistent volume and an S3-compatible backend, with the intended backup and restore procedure.

## Assumptions And Open Questions

- The confirmed scope is private Storage and read-only workflow use. The design and architecture specify proposed MVP defaults for review, including the first reader and limits.
- Decide whether additional readers and file types belong in the next increment based on acceptance of the initial loop.

## Related Artifacts

- [Chat attachment storage requirement](REQ-0080-attachment-storage.md)
- [Storage MVP design](DES-0010-storage-mvp.md)
- [Storage MVP architecture](ARCH-0006-storage-mvp.md)
- [Storage MVP plan](PLAN-0022-storage-mvp.md)
