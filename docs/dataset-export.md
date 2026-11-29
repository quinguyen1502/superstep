# Dataset exports

A Python or TypeScript project that uses Dataset nodes or Agent tools includes `datasets.json`. It lists each deployment binding, the field contract, and the operations the workflow uses. Multiple nodes and tools that use the same dataset share one binding. Display labels, Studio dataset IDs, row snapshots, and token values are absent from the contract.

## Superstep API

For a connected binding, set `_BACKEND` to `superstep`. Set `_API_URL` to the base URL of the destination Superstep server, `_ID` to the destination dataset ID, and `_API_TOKEN` to a Dataset token issued for that dataset. The token needs read permission for Find rows, Aggregate rows and Get row, and write permission for Insert row and Upsert row. Delete row requires a token with **Allow row deletion**, independent of read and write permission. An Agent tool uses read permission for Find rows and write permission when it may insert or upsert rows.

A valid token without the permission for the requested operation gets `403 DATASET_TOKEN_SCOPE`. Invalid or revoked tokens and tokens issued for another dataset get `401 AUTH_TOKEN_INVALID`. A token with write but not read permission receives identifiers only. Insert row and Upsert row then return `{"row": {"id": "...", "revision": 1}, "inserted": true}` with no `values`, including when a receipt is replayed. Such a token must send `"fields": []`; a non-empty `fields` list returns `403 DATASET_GRANT_DENIED` and nothing is written. `fields` may be empty only for Insert row and Upsert row, where it asks for identifiers only for any token. Upsert still reports `inserted: false` when the key exists, so a write-only token can learn whether a key value is present; use Insert row when that must stay hidden. An upsert that leaves every value unchanged keeps the row's `revision` and `updated` time. Use an HTTPS server URL for deployments and a separate destination dataset when running write examples.

### Wire format

Send `POST /api/datasets/{dataset_id}/connected` with `Authorization: Bearer dsat_…` and a JSON body. The [public OpenAPI spec](api/openapi.public.json) documents the request and response types and includes examples for all six operations. A running server serves the same spec at `/openapi.public.json` with Swagger at `/docs/public`. The request contains `version: 1`, one of `find_rows`, `aggregate_rows`, `get_row`, `insert_row`, `upsert_row`, and `delete_row` in `operation`, the binding's `columns`, an explicit `fields` projection, and operation-specific `arguments`. The schema uses stable keys with `kind`, `required`, `unique`, `default`, and `options`. The server checks the contract against the destination before accessing rows. Additional destination columns are allowed when they are compatible with the operation.

Find accepts typed filters, sorting and paging. Aggregate accepts summary functions, filters, and an optional grouping column. Get accepts `row_id`. Insert and Upsert accept a `values` object, and Upsert also requires its unique `key`. Delete accepts either `row_id`, or a unique `key` with its `value`, and returns `{row_id, deleted}`. Write and delete requests carry an `operation_id` of at most 128 characters. Scope is the token record, which stays the same when its secret is rotated. Retry an uncertain write with the same identity and arguments. During the receipt window, an exact retry returns the original row ID and insert outcome. If the row still exists, readable callers receive its current revision and projected values. After deletion, a retry returns the stored identifiers and never recreates the row while the receipt is retained. The Studio worker expires receipts after 30 days by default (`STUDIO_DATASET_RECEIPT_DAYS`). An expired identity can be processed as a new write. A different payload with that identity returns `DATASET_RECEIPT_CONFLICT`. The adapters reuse the same body on a transport retry.

Responses use the standard Superstep API envelope. `AUTH_REQUIRED` means the Authorization header is missing. `AUTH_TOKEN_INVALID` covers invalid or revoked tokens and tokens issued for another dataset. For a valid token with insufficient permission, check `DATASET_TOKEN_SCOPE`, or `DATASET_GRANT_DENIED` if a write-only token requested projected fields. `DATASET_BINDING_SCHEMA_MISMATCH` identifies the first incompatible field. `DATASET_SCHEMA_CONFLICT` means the destination changed during the request. In generated code, `DATASET_BINDING_MISSING` names the environment variables to set, `DATASET_BINDING_INVALID` reports invalid connection settings, and `DATASET_TRANSPORT_ERROR` indicates that the response could not be used.


### Grouped filters in the connected API

Find rows accepts either the existing `filters` and `filter_mode` arguments or a
`filter_tree`. A group has `type: "group"`, `conjunction: "and" | "or"`, and
`children`. A rule has `type: "rule"`, `field`, `op`, and `value`. A tree
supports three group levels and 20 rules. The `in` and `not_in` operators
take 1 to 50 values of the field's type. Null cells match `not_in` and
`not_contains`, and `not_contains` ignores case. The generated Python and
TypeScript runtimes accept the same filter tree and operators.

## Python standalone

An exported Python project can read a connected dataset and write to a standalone database in the same run. Pick backends independently for bindings with no Relation between them.

| Backend | Settings for each binding |
| --- | --- |
| `sqlite` | `_SQLITE_PATH` for the SQLite file and `_ID` for a stable dataset name in that file |
| `postgresql` | `_POSTGRES_DSN` for an existing PostgreSQL database and `_ID` for a stable dataset name in it |

Set `_BACKEND` to the chosen value. Install the requirements, export the environment variables, and run `python agent.py --setup-datasets`. Setup creates the project tables and initializes each standalone binding with its exported schema. Repeating setup with the same schema preserves rows and receipt identities. Run setup after upgrading an existing standalone export to strip cell snapshots from old receipts. Older receipts start their retention window at migration because their original timestamps were unavailable. The PostgreSQL account needs table creation privileges for setup and read/write privileges on the project tables at runtime.

The startup check reports `DATASET_SETUP_REQUIRED` when a database or binding has not been initialized. `DATASET_BINDING_SCHEMA_MISMATCH` identifies a binding whose stored schema differs from the export. Setup rejects incompatible changes and preserves the stored schema and rows. Standalone retries with the same operation ID and arguments return the previously stored result.

Delete row takes the same writer lock as Insert row and Upsert row, removes the row and its unique keys, and stores a receipt. A row that is already gone returns `DATASET_ROW_NOT_FOUND` and stores no receipt. An Agent tool that may insert or upsert rows sends only its configured write fields, and it receives row values only when it can also Find rows. Otherwise the model gets the row id and whether the row was inserted. Each model call gets its own operation ID, so a retried graph step replays the call and a later call writes again.

### Relation bindings in Python and TypeScript projects

Python and TypeScript exports list a Relation dependency by `target_binding` and `display_key`. This adds a separate binding for the target even when the workflow only uses the source. Configure both with distinct destination IDs and the same backend. For Connected, use the same Superstep base URL. The adapter resolves aliases to deployment IDs at request time and sends each affected target's read token when writing or clearing links. Source reads return only row IDs.

For standalone, configure both with the same resolved SQLite path or the same normalized PostgreSQL DSN. Run setup to initialize the edge table and validate the target binding. A target row must already exist before a workflow can link to it. The row, link and receipt commit together. Deleting a referenced target fails until its links are cleared. Run setup again on upgrades and use a Relation-aware runtime for any binding that shares this storage.

Snapshot consent applies to each binding. Setup keeps source snapshot link IDs and resolves them against target rows already stored or restored from a separately selected snapshot in the same setup transaction. Snapshot restore preserves existing rows and their links. If a new source row references a missing target, the affected database transaction rolls back. To restore into a destination with different row IDs, map the links to existing target rows before importing.

## TypeScript standalone

An exported TypeScript project can read a connected dataset and write to a standalone database in the same run. Pick backends independently for bindings with no Relation between them. The settings are the same as for Python: `_SQLITE_PATH` or `_POSTGRES_DSN`, plus `_ID` and `_BACKEND`.

SQLite uses the runtime's built-in `node:sqlite` module. Node.js 22.13 or newer includes it. Node.js 22.5 through 22.12 also need `NODE_OPTIONS=--experimental-sqlite`. Deno 2.2 or newer includes the same module. PostgreSQL uses the `pg` package, which the project `package.json` declares. The single-file export imports it as `npm:pg@^8` so Deno can fetch it.

Install the project dependencies, export the environment variables, and run `npx tsx agent.ts --setup-datasets` or `deno run --allow-env --allow-read --allow-write --allow-net --allow-sys=homedir agent.ts --setup-datasets`. Setup creates the project tables and initializes each standalone binding with its exported schema. Repeating setup with the same schema preserves rows and receipt identities. Run setup after upgrading an existing standalone export to strip cell snapshots from old receipts. Older receipts start their retention window at migration because their original timestamps were unavailable. The PostgreSQL account needs table creation privileges for setup and read/write privileges on the project tables at runtime.

The startup check reports `DATASET_SETUP_REQUIRED` when a database or binding has not been initialized. `DATASET_BINDING_SCHEMA_MISMATCH` identifies a binding whose stored schema differs from the export. `DATASET_STORAGE_ERROR` reports that SQLite is unavailable or the database could not be opened. Setup rejects incompatible changes and preserves the stored schema and rows. Standalone retries with the same operation ID and arguments return the previously stored result.

Delete row, Agent insert and Agent upsert behave as in Python. Delete takes the writer lock, removes the row and its unique keys, and stores a receipt, while a row that is already gone returns `DATASET_ROW_NOT_FOUND` without a receipt. An Agent write sends only its configured write fields, with one operation ID for each model call.

The project download can prefill `_BACKEND` for a binding. The generated graph still reads the backend from the environment, so a deployment can change it without a new export. A snapshot is off unless that binding is explicitly selected and its backend is SQLite or PostgreSQL. The caller needs read access to the dataset. A snapshot holds at most 1,000 rows in `dataset-snapshots.json` and is the only row data in the archive. Setup imports a snapshot row when its id is not already stored. An existing row is left unchanged, including its values. A snapshot whose schema does not match the binding is rejected.

Standalone Dataset writes keep identifier-only receipts for 30 days by default. Both runtimes use `STUDIO_DATASET_RECEIPT_DAYS` and expire old receipts before writes. Replaying a retained receipt projects current values when the row still exists, or returns identifiers after deletion. An unchanged upsert retains the revision and update time. Find uses case-insensitive contains, search and text sorting, and `ne` includes null cells.

### Dataset aggregation

In Studio, a Dataset node or an Agent tool with Aggregate enabled can run
`aggregate_rows` with a read grant. The call takes `summaries` as a map of
column keys to summary functions, the same flat filters or `filter_tree` as
Find rows, and an optional `group_by` column. Both summarized and grouping
columns must be in the binding's configured `fields`. The summary functions
are `count` (filled cells), `empty_count`, `empty_percent`, `unique_count`,
plus `sum`, `avg`, `min`, and `max` where supported by the column type.

The result contains `group_by`, `groups`, and `truncated`. Each group has
`group` (the typed grouping value or null), `total` (the count of matching
rows in that group), and `values` (the requested statistics). With a grouping
column, the result includes up to 20 groups, by descending total then
ascending key with null last on ties. Without a grouping column there is one
group with a null key, even when the filter matches zero rows.

Python and TypeScript exports implement the same aggregation contract on
Superstep, SQLite and PostgreSQL.

### Scalar and system column types

Studio supports `long_text` (multiline text up to 16,384 characters, without a
unique constraint) and `url` (an absolute HTTP or HTTPS URL). The editable
columns are available to Studio, Dataset nodes, Agent tools, and CSV import.
`created_time` and `updated_time` are UTC timestamps derived from row metadata,
including for existing rows. Reads, filters, sorting, and CSV export can use
these fields. CSV import leaves the system fields unmapped, and attempts to
write them through a row operation fail with `DATASET_COLUMN_READ_ONLY`.


### Multi-select and auto-number

`multi_select` accepts an array of declared option strings and stores values in
schema option order. An unselected optional value is null. Filters accept
`contains_any`, `contains_all`, and `is_null`. CSV represents selections as
semicolon-delimited values and disallows semicolons inside option names.

`auto_number` is a read-only positive integer. Successful row inserts reserve a
number under the dataset write lock. A newly added auto-number column receives
consecutive values, ordered by row creation time and row ID. Deletion leaves
the counter unchanged. CSV exports the generated value and skips the column
on import.

### Column rules and formatting

Dataset columns can have `validation_rules` for text length, numeric bounds
and integers, date bounds, or allowed email domains. Server-side rules apply
to all row writes, including CSV import, connected credentials, and workflow
operations. Rules that conflict with existing data produce a count and up to
five row IDs and leave the schema revision unchanged.

`display_format` affects only Studio presentation. Numeric options are
`decimals`, `thousands`, `style` and `currency`. Calendar date options use
`date_style`. Node output, CSV, stored values and comparisons use the
underlying typed values.

### Phase 3 runtime support

Both exporters support grouped filters, the Phase 3 operators and column types,
aggregate results, and column validation rules on Superstep, SQLite and
PostgreSQL. The connected contract checks the rules against the
server schema. Running `--setup-datasets` also upgrades existing standalone
storage with the auto-number watermark.

### Formula columns

Enable `STUDIO_ENABLE_DATASET_FORMULAS=1` to add or edit Formula expressions
in Studio or through the schema API. Existing formulas recalculate when inputs
change, including when the configuration flag is disabled.

The binding contract records each Formula column's scalar result kind and
`formula` metadata with `version: 1` and `expression`. Dataset nodes and Agent
tools can select, filter and aggregate those results using their existing grants.
Formula columns are read-only. Use the input fields for insert and upsert.
A connected target must have compatible definitions, including the Formula
expression and its input columns from the export. Re-export after changing a
definition before switching to the updated target.

Both standalone runtimes compute the result in the write transaction. Snapshot
setup also computes the result from the saved inputs. Repeating setup does not
change existing rows. A missing input can yield null. A calculation error
also yields null and appears in `formula_errors` when the affected field is part
of the row projection. Write-only responses contain identifiers.

After upgrading an existing standalone export, run its `--setup-datasets`
command to add the nullable diagnostic column. Existing regular bindings,
rows and receipts are preserved. If a binding's Formula definition changes,
setup reports a schema mismatch. Use a new standalone Dataset ID and import
data with a compatible snapshot or populate it through the new binding.

For a Studio server rollback, freeze writes to affected datasets and back up
the database. Active Formula definitions block downgrade to a schema without
Formula support. Retain the definitions and results, then restore a pre-Formula
backup or remove the Formula columns before downgrading.

### Relation IDs in Connected and workflow operations

A Connected Relation field carries `kind: "relation"` and a `relation`
definition with `target_dataset_id` and `display_key`. Match the destination
schema when configuring the client. An authorized find or get can project the
linked row ID. Filters compare IDs with `eq` and `ne`, or use `is_null`
and `not_null`.

When an insert or upsert assigns a Relation field, pass the target row ID
as its value and a read token for the target Dataset in
`relation_credentials`. Each entry has `dataset_id` and `token`. Supply one
credential per target Dataset included in the write. An explicit null clears
the link and requires the same target authorization. Omit the field to
preserve an existing link during upsert. Clients use the
`relation_credentials` keyword in Python and `relationCredentials` in
TypeScript. Keep these credentials in deployment secrets.

The Connected endpoint resolves the source and target credentials on its own
server. It validates the target definition, ownership scope and row before
applying a write. One transaction applies scalar values, links and the write
receipt. Missing or unusable target credentials and unknown target rows use
`DATASET_RELATION_TARGET_INVALID`. Relation credentials and display labels are
excluded from receipts and responses. A write-only source token still receives
row identifiers only.

A saved Dataset node uses its source grant and a separate read grant on
each Dataset it links to. Configure the target row ID directly or map it
from workflow state. An Agent can project and filter link identities with its
existing read grant. Relation mappings in Agent writes remain disabled.

`STUDIO_ENABLE_DATASET_RELATIONS=1` enables these write mappings. For CSV,
explicitly map the column of destination row IDs to an existing Relation
column. The signed-in caller needs access to both Datasets. Check rows before
import to see invalid IDs. A failed import leaves rows and edges unchanged.
Automatic mapping skips Relation columns, and creating a Dataset from a CSV
uses ordinary column types.
