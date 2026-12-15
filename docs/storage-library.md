# Private Storage API

The Storage preview is enabled by default (`STUDIO_ENABLE_STORAGE=1`; set `STUDIO_ENABLE_STORAGE=0`
to turn it off). In demo mode (`STUDIO_DEMO_MODE=true`), Storage stays read-only with the seeded
sample collection. Studio discovers availability from `storage_enabled` in `GET /api/health`. The
API uses the same Studio session or bearer authentication as Datasets.

## Collections and files

Use `/api/storage/collections` as the collection endpoint. List with `GET` and create with `POST`
using a `name` and optional `team_id`. An omitted team gives the current user a personal collection.
Team collections are visible to team members. A user with resource management permission may
create collections and modify files within collections they can access.

- `GET /{collection_id}` returns collection permissions and ready-file usage. `DELETE /{collection_id}`
  removes an empty collection.
- `GET /{collection_id}/files` lists ready files. Set `q` to search names. Collection and file lists
  accept `limit` and `offset` and return `next_offset` when more results are available.
- `POST /{collection_id}/files` uploads one raw file body. Put the percent-encoded UTF-8 basename
  in `X-File-Name` (for example, `encodeURIComponent(file.name)` in JavaScript). Set
  `Content-Type` to the file type, or use `application/octet-stream`. Supply the existing Studio
  CSRF header for cookie-based writes. An optional `Idempotency-Key` identifies one upload within
  the current user's collection. Retrying the same key and payload returns the same file ID once
  ready. A changed payload or an upload still in progress returns a conflict.
- `GET /{collection_id}/files/{file_id}` returns metadata for one ready file.
- `GET /{collection_id}/files/{file_id}/download` streams a private attachment after authorization.
  Use `DELETE /{collection_id}/files/{file_id}` to remove it. File and collection identifiers are
  opaque. Failed upload attempts and files marked for deletion stay out of listing and download.

## Workflow read grants and LLM steps

Workflows do not read Storage collections implicitly. A collection manager grants read access to an
in-scope saved workflow before an LLM node can consume files from it:

- Personal collections may only be granted to workflows owned by the same user.
- Team collections may only be granted to workflows owned by a current member of that team and
  shared with that team.
- `GET /{collection_id}/access` lists current workflow grants and eligible workflows.
- `GET /{collection_id}/access/grants/{workflow_id}` checks grant and scope status for a workflow.
- `PUT /{collection_id}/access/grants/{workflow_id}` grants read access; `DELETE` revokes it.

An LLM node configures `storage_file` with `collection_id` and either a selected `file_id`
(`source: "file"`) or a string workflow state field (`source: "input"`, `field`). During an
interactive Studio run (`ui`) or workflow test run (`test`), the runtime re-checks the actor's
collection and workflow access, the workflow grant, and scope alignment before streaming up to
`STUDIO_STORAGE_READ_MAX_KB` KiB (default `64`) of UTF-8 `.txt` or `.csv` content straight into
the model call. File contents stay transient to the model boundary and are not persisted to run
state, checkpoints, or traces. Public triggers, automated schedules, chat runs, demo mode, and Code
sandboxes do not read Storage files. Python and TypeScript exports connect at runtime via the Public
v1 Storage API using `SUPERSTEP_URL` and scoped `sttok_` tokens from environment variables.

## Deployment

### Supported execution scope and bounds

- **Supported runs**: Interactive Studio runs (`ui`), workflow test runs (`test`, including subgraphs running under the child workflow's own collection grant), and exported Python/TypeScript workflows when configured with `SUPERSTEP_URL`, `STORAGE_COLLECTION_<n>_ID`, and scoped `STORAGE_COLLECTION_<n>_TOKEN` (`sttok_`) environment variables (never embedded in code).
- **Excluded triggers and runtimes**: Public/webhook API triggers (`api`), scheduled runs (`schedule`), Studio/public/channel chat runs (`chat`), demo mode (`STUDIO_DEMO_MODE=true`), unsaved ad-hoc workflow runs, and Code sandboxes. Unsupported triggers and demo mode workflow reads fail explicitly with `STORAGE_TRIGGER_UNAVAILABLE` (or `STORAGE_DISABLED` when Storage is disabled with `STUDIO_ENABLE_STORAGE=0`; unsaved workflows return `STORAGE_GRANT_DENIED`).
- **Default bounds**: 10 MiB per uploaded file (`STUDIO_STORAGE_MAX_FILE_MB`), 512 MiB and 1,000 files per collection (`STUDIO_STORAGE_MAX_COLLECTION_MB`, `STUDIO_STORAGE_MAX_COLLECTION_FILES`), and 64 KiB of UTF-8 `.txt`/`.csv` content per LLM call (`STUDIO_STORAGE_READ_MAX_KB`). Pending uploads and unswept deletions count toward collection quota to bound stored bytes. A worker retries file cleanup and removes library-owned orphaned files after the grace period.

### Backends, backup, and restore

Filesystem Storage (`STUDIO_STORAGE_BACKEND=fs`) uses a dedicated persistent directory shared by the API and worker (`/data/storage` in Compose and container images). For S3-compatible storage select `STUDIO_STORAGE_BACKEND=s3` and set `STUDIO_STORAGE_S3_BUCKET` and the connection variables in [environment settings](deploy/env-vars.md). A `storage-library/` segment is appended to the configured S3 prefix. Use an installation-specific prefix with a shared bucket, a private bucket policy, and an incomplete multipart upload expiration rule.

Back up database metadata together with the file bytes before relying on recovery (chat attachment backup commands continue to manage only chat files under `STUDIO_ATTACHMENT_STORAGE`, whose keys and lifecycle stay independent):

- **Filesystem (`fs`)**: Back up the database (SQLite file or PostgreSQL `pg_dump`) together with the `STUDIO_STORAGE_FS_PATH` directory. On restore, restore both the database and the `STUDIO_STORAGE_FS_PATH` archive while keeping the exact same `STUDIO_STORAGE_FS_PATH` path.
- **S3-compatible (`s3`)**: Back up the database together with all objects under `<bucket>/<prefix>/storage-library/`. On restore, restore both the database and those objects under the same `STUDIO_STORAGE_S3_ENDPOINT`, `STUDIO_STORAGE_S3_BUCKET`, and `STUDIO_STORAGE_S3_PREFIX`.

Restoring database metadata alone after the bytes are lost leaves files unreadable (`STORAGE_FILE_NOT_FOUND`). Changing `STUDIO_STORAGE_FS_PATH`, `STUDIO_STORAGE_S3_ENDPOINT`, `STUDIO_STORAGE_S3_BUCKET`, or `STUDIO_STORAGE_S3_PREFIX` without migrating stored records causes reads to fail with `STORAGE_BACKEND_UNAVAILABLE`. Disabling `STUDIO_ENABLE_STORAGE=0` hides the routes and Studio UI while preserving existing database metadata and stored bytes for later re-enablement.
