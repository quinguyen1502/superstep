# Private Storage API

The Storage preview is enabled with `STUDIO_ENABLE_STORAGE=1`. Studio discovers availability from
`storage_enabled` in `GET /api/health`. Storage is disabled in demo mode. The API uses the same
Studio session or bearer authentication as Datasets.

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
- `GET /{collection_id}/files/{file_id}/download` streams a private attachment after authorization.
  Use `DELETE /{collection_id}/files/{file_id}` to remove it. File and collection identifiers are
  opaque. Failed upload attempts and files marked for deletion stay out of listing and download.

## Deployment

Filesystem Storage uses a dedicated persistent directory shared by the API and worker. Compose
and the published images default to `/data/storage`. For S3-compatible storage select
`STUDIO_STORAGE_BACKEND=s3` and set `STUDIO_STORAGE_S3_BUCKET` and the connection variables in
[environment settings](deploy/env-vars.md). A `storage-library/` segment is appended to the
configured S3 prefix. Use an installation-specific prefix with a shared bucket and a private
bucket policy. Configure incomplete multipart upload expiration for the bucket.

The defaults are 10 MiB per file, 512 MiB and 1,000 files per collection. Pending uploads and
unswept deletions count toward quota to bound stored bytes. A worker retries file cleanup and
removes library-owned orphaned files after the grace period. Back up the database together with
the storage directory or object prefix before relying on recovery. Existing chat attachment
backup commands handle chat files. Preserve the library location when restoring metadata. A
backend location change requires retaining the original configuration for reads or moving the
data with a separately verified procedure. Disabling the preview preserves metadata and bytes.
