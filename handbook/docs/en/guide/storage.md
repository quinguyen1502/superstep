# Storage

Private Storage gives Studio users an access-controlled file library where files can be uploaded once and reused by authorized workflows.

Storage is enabled by default (`STUDIO_ENABLE_STORAGE=1`). Set `STUDIO_ENABLE_STORAGE=0` on both the API and worker processes to disable it. In public demo mode (`STUDIO_DEMO_MODE=true`), sample Storage collections remain read-only while workflow file reads are disabled. See [Configuration](../reference/configuration.md#storage-preview).

## Collections, upload, and preview {#library}

Open **Storage** from the Studio navigation to browse personal and team collections you can access. Users with `resources.manage` permission can create collections, upload files, and delete files or empty collections; viewers can browse, preview, and download files without modifying them.

![Private Storage collection with file list and layout switch](../images/storage-library.png)

- **Ownership**: Leave team empty for a personal collection, or select a team to share visibility with team members. Only collection managers (personal owner, or team member with `resources.manage`) can upload, grant workflow access, or delete.
- **Upload with safe retry**: Click **Upload file** to open the upload dialog, drop a file, or browse from disk. Each upload generates an idempotent request key so retrying a failed transfer recovers safely without creating duplicate files. Interrupted or unverified uploads never enter the file list or workflow pickers.
- **List and grid layout**: Switch between **List** and **Grid** views (saved per browser), collapse or expand the collection sidebar, and filter files by name.
- **Bounded read-only preview**: Open any file to preview UTF-8 CSV/TSV tables (table and raw views), formatted JSON, plain text, images, PDFs, audio, or video in the browser. Oversized or binary files fall back to **Download**.
- **Delete confirmation**: Removing a file or an empty collection requires typing its exact name. Collections containing files cannot be deleted until all files are removed.

## Reading files in workflows {#workflows}

Workflows cannot read Storage collections implicitly. An authorized collection manager must first grant read access on the **Workflow access** tab of the collection:

- **Personal collection**: Can be granted only to workflows owned by the same user.
- **Team collection**: Can be granted only to workflows owned by a current team member and shared with that team.

In an **LLM** node's **Settings** tab, enable **Read Storage file**, select the collection, and choose one of two sources:

- **Selected file**: Pick a ready file statically from the collection.
- **File ID from state field**: Bind a string state field (such as `doc_id`) that supplies the file ID at runtime.

![LLM node configured to read a Storage file with a completed run trace](../images/storage-workflow.png)

During execution, the server re-checks the current actor's collection access, the workflow's collection grant, and scope alignment before streaming up to `STUDIO_STORAGE_READ_MAX_KB` KiB (default `64`) of UTF-8 `.txt` or `.csv` content straight into the model call. File contents remain transient to the model call boundary and are never saved into run state, trace events, or checkpoints. If a saved collection or file is deleted or its grant is revoked, the Settings panel hides inaccessible metadata and prompts the editor to pick another file or restore access.

### Supported execution scope {#execution-scope}

| Surface or trigger | Can read Storage files? | Behavior |
| --- | --- | --- |
| Studio interactive **Run** (`ui`) | Yes | Streams UTF-8 `.txt`/`.csv` files when workflow grant and actor access hold. |
| Studio **Workflow tests** (`test`) | Yes | Checks grants and reads bounded file content during test runs. |
| **Subgraph** child workflow (`ui` or `test`) | Yes | Checked against the child workflow's own collection grant and owner/team scope. |
| API / webhook triggers (`api`) | No | Fails explicitly (`STORAGE_TRIGGER_UNAVAILABLE`). |
| Scheduled runs (`schedule`) | No | Fails explicitly (`STORAGE_TRIGGER_UNAVAILABLE`). |
| Studio Chat, public chat `/c/{slug}`, channel triggers (`chat`) | No | Fails explicitly (`STORAGE_TRIGGER_UNAVAILABLE`). |
| Demo mode (`STUDIO_DEMO_MODE=true`) | No | Sample Storage collections can be browsed, previewed, and downloaded read-only, while workflow runtime reads fail (`STORAGE_TRIGGER_UNAVAILABLE`, or `STORAGE_DISABLED` if `STUDIO_ENABLE_STORAGE=0`). |
| Unsaved ad-hoc workflow runs | No | Refused (`STORAGE_GRANT_DENIED`). |
| Code sandboxes (Python / TypeScript Tool nodes) | No | Code nodes receive no Storage credentials, network access, or filesystem mounts. |
| Python and TypeScript workflow exports | No | Export refuses workflows referencing Storage files (`STORAGE_EXPORT_UNAVAILABLE`). |

## Backends, limits, and chat attachments {#backends-and-limits}

Configure `STUDIO_STORAGE_BACKEND` to select where file bytes are stored:

- **`fs` (default)**: Stores objects under `STUDIO_STORAGE_FS_PATH` (`/data/storage` in containers). Mount the same persistent volume across `api` and `worker` instances. Must be a dedicated directory separate from the database and `STUDIO_ATTACHMENT_FS_PATH`.
- **`s3`**: Streams objects to an S3-compatible bucket (`STUDIO_STORAGE_S3_BUCKET`, optional `STUDIO_STORAGE_S3_PREFIX` plus an automatic `storage-library/` segment). Use a private bucket policy and configure an expiration rule for incomplete multipart uploads.

Chat attachments (`STUDIO_ATTACHMENT_STORAGE`) retain their own database table, object keys, and retention sweep completely independent of Private Storage.

| Bound | Default environment variable | Default value |
| --- | --- | --- |
| Max upload file size | `STUDIO_STORAGE_MAX_FILE_MB` | `10` MiB |
| Collection byte quota | `STUDIO_STORAGE_MAX_COLLECTION_MB` | `512` MiB |
| Collection file count quota | `STUDIO_STORAGE_MAX_COLLECTION_FILES` | `1,000` files |
| Workflow LLM read budget | `STUDIO_STORAGE_READ_MAX_KB` | `64` KiB (UTF-8 `.txt`, `.csv`) |

## Backup, restore, upgrade, and disablement {#backup-and-recovery}

Because file bytes live outside the relational database, **a database backup alone is not enough to recover Private Storage**. Always back up the database metadata (`storage_collections`, `storage_files`, `storage_workflow_grants`) together with the Storage bytes at a matching point in time.

### Filesystem (`fs`) backup and restore

1. Pause writes or run during a maintenance window, then back up the database (copy the SQLite database file or run `pg_dump` for PostgreSQL).
2. Archive the entire `STUDIO_STORAGE_FS_PATH` directory alongside the database dump (for example `tar -czf storage-fs.tar.gz -C /data storage`).
3. On restore onto a clean host or container, restore the database first, extract the archive into the **exact same `STUDIO_STORAGE_FS_PATH`**, and start Superstep with the same configuration.

### S3-compatible (`s3`) backup and restore

1. Configure bucket versioning or object replication on `STUDIO_STORAGE_S3_BUCKET`, and snapshot all objects under `<prefix>/storage-library/` together with a consistent database backup (`pg_dump` or SQLite copy).
2. On restore, restore both the database and the `<prefix>/storage-library/` objects, keeping the same `STUDIO_STORAGE_S3_ENDPOINT`, `STUDIO_STORAGE_S3_BUCKET`, and `STUDIO_STORAGE_S3_PREFIX`.

If database rows are restored after the Storage bytes are lost, reads fail with `STORAGE_FILE_NOT_FOUND`. If files are restored to a different path, bucket, endpoint, or prefix without migrating metadata records, reads fail with `STORAGE_BACKEND_UNAVAILABLE`.

### Upgrades and disablement

Storage schema migrations are additive and run automatically on startup. Downgrading past the Storage migrations is guarded until grants and empty collections are removed cleanly so stored references are never orphaned accidentally.

To turn the feature off without losing data, set `STUDIO_ENABLE_STORAGE=0` and restart the API and workers. Existing collections, files, workflow grants, and stored bytes remain untouched on disk or in the bucket and resume working if `STUDIO_ENABLE_STORAGE=1` is enabled again.
