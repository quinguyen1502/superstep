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

- **Workflow grants (`read`, `write`, `read_write`)**: Grant workflows read-only, write-only, or read-write access to personal collections (same owner) or team collections (owner is a team member and workflow is shared with that team). Writing requires a manager grant (`resources.manage`).

## Reading and writing files in workflows {#workflows}

Workflows cannot access Storage collections implicitly. An authorized collection manager must first grant access on the **Workflow access** tab of the collection (`read`, `write`, or `read_write`). Three workflow integration modes are supported:

- **LLM node (Settings → Read Storage file)**: Pick a static file or bind a state field (`doc_id`) to stream up to `STUDIO_STORAGE_READ_MAX_KB` KiB (default `64`) of UTF-8 `.txt`, `.csv`, `.md`, or `.json` content straight into the model prompt.
- **Storage node (`read_file`, `write_file`, `list_files`)**: Dedicated canvas node to read a selected/state-bound file, list/search collection files, or write UTF-8 `.txt`/`.csv`/`.md`/`.json` output. Writes use deterministic idempotency keys per node retry and skip mutations during `dry_run` / test previews.
- **Agent Storage tool (`list_files`, `read_file`, `write_file`)**: Grant an Agent controlled operations inside one collection under its workflow grant.

During execution, the server re-checks the actor's collection access, workflow grant permission (`read`, `write`, or `read_write`), `resources.manage` on writes, and team/owner scope alignment. File contents and written payloads are never saved into run state, checkpoints, or traces. Public triggers reject Storage reads (`STORAGE_TRIGGER_UNAVAILABLE`), while exported Python/TypeScript workflows call Superstep's Public v1 Storage API using `SUPERSTEP_URL` and scoped `sttok_` tokens from environment variables.

## Public Share Links {#public-shares}

Collection managers can open **Share links** (or click the share icon on any file row) to issue a read-only public link for an entire collection or a single file, with optional expiration (`24 hours`, `7 days`, `30 days`, `90 days`, or never expires).

- **Token hygiene**: Share secrets (`stsh_…`) are kept only in the URL fragment (`/storage-view#<token>`) and sent to `/api/public/v1/storage-view` via the `X-Storage-Share` header so tokens never appear in server access logs or `Referer` headers. Only a SHA-256 hash is stored in `storage_shares`.
- **Controls**: Rotate a link to invalidate its previous URL immediately, or revoke it via name confirmation (`ConfirmDeleteDialog`). Public downloads enforce `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox`, `Cache-Control: no-store`, and configurable IP/link rate limits (`STUDIO_PUBLIC_STORAGE_RATE_IP`, `STUDIO_PUBLIC_STORAGE_RATE_LINK`).

## Studio MCP authoring tools {#studio-mcp}

The Studio Authoring MCP server (`/mcp/studio`, `studio:read` and `studio:write`) exposes six non-destructive Storage tools for AI assistants:

- `studio_list_storage_collections`, `studio_list_storage_files`, `studio_read_storage_file` (`studio:read`)
- `studio_create_storage_collection`, `studio_upload_storage_text_file`, `studio_grant_storage_workflow` (`studio:write`)

## Storage API v1 and SDKs {#api-and-sdks}

External services can access one collection over the public REST API (`/api/v1/storage/collections/{collection_id}/files`) using a scoped Bearer token (`sttok_…`) created under **Workflow access → Storage API tokens** with `read`, `write`, or `read_write` scope and an optional **Allow file deletion** toggle.

=== "Python SDK"

    ```python
    from superstep import StorageClient

    with StorageClient(base_url="https://studio.example.com", collection_id="<collection_id>", token="sttok_...") as storage:
        uploaded = storage.upload_file("notes.md", "# Summary\nReady\n", content_type="text/markdown")
        files = storage.list_files(q="notes")
        data = storage.download_file(uploaded["id"])
    ```

=== "TypeScript SDK"

    ```ts
    import { StorageClient } from '@superstep/sdk'

    const storage = new StorageClient({
      baseUrl: 'https://studio.example.com',
      collectionId: '<collection_id>',
      token: 'sttok_...',
    })
    const uploaded = await storage.uploadFile('notes.md', '# Summary\nReady\n', { contentType: 'text/markdown' })
    const files = await storage.listFiles({ q: 'notes' })
    const bytes = await storage.downloadFile(uploaded.id)
    ```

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
| Python and TypeScript workflow exports | Yes (via Storage API v1) | Generates `storageCall` / `storage_call` and attachment helpers reading `SUPERSTEP_URL`, `STORAGE_COLLECTION_<n>_ID`, `STORAGE_COLLECTION_<n>_TOKEN` (`sttok_`), and static `STORAGE_FILE_<m>_ID` from environment variables; never embeds Studio IDs or secrets, and mocks cleanly offline when unconfigured. |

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
| Workflow LLM read budget | `STUDIO_STORAGE_READ_MAX_KB` | `64` KiB (UTF-8 `.txt`, `.csv`, `.md`, `.json`) |
| Public Share IP rate limit | `STUDIO_PUBLIC_STORAGE_RATE_IP` | `120` requests / min |
| Public Share link rate limit | `STUDIO_PUBLIC_STORAGE_RATE_LINK` | `300` requests / min |

## Backup, restore, upgrade, and disablement {#backup-and-recovery}

Because file bytes live outside the relational database, **a database backup alone is not enough to recover Private Storage**. Always back up the database metadata (`storage_collections`, `storage_files`, `storage_workflow_grants`, `storage_shares`, `storage_api_tokens`) together with the Storage bytes at a matching point in time.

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
