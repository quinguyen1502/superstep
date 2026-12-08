"""Standalone TypeScript Dataset DDL, receipts, snapshots, and normalization."""

STANDALONE_STORAGE = r'''async function openDataset(binding: string, group: LocalDatasetGroup): Promise<SqlConnection> {
  try {
    return group.backend === "sqlite" ? await openSqlite(binding, group.location) : await openPostgres(binding, group.location);
  } catch (error) {
    if (error instanceof Error && error.message.startsWith("DATASET_")) throw error;
    datasetFail("DATASET_STORAGE_ERROR", { binding });
  }
}

const DATASET_DDL = [
  `CREATE TABLE IF NOT EXISTS superstep_dataset_definitions (
    dataset_id VARCHAR(100) PRIMARY KEY,
    contract TEXT NOT NULL,
    auto_number_counter BIGINT NOT NULL DEFAULT 0)`,
  `CREATE TABLE IF NOT EXISTS superstep_dataset_rows (
    dataset_id VARCHAR(100) NOT NULL REFERENCES superstep_dataset_definitions (dataset_id),
    id VARCHAR(32) NOT NULL,
    "values" TEXT NOT NULL,
    formula_errors JSON,
    revision INTEGER NOT NULL,
    created DOUBLE PRECISION NOT NULL,
    updated DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (dataset_id, id))`,
  `CREATE INDEX IF NOT EXISTS ix_superstep_dataset_rows_order ON superstep_dataset_rows (dataset_id, created, id)`,
  `CREATE TABLE IF NOT EXISTS superstep_dataset_keys (
    dataset_id VARCHAR(100) NOT NULL,
    field VARCHAR(63) NOT NULL,
    digest VARCHAR(64) NOT NULL,
    row_id VARCHAR(32) NOT NULL,
    PRIMARY KEY (dataset_id, field, digest),
    FOREIGN KEY (dataset_id, row_id) REFERENCES superstep_dataset_rows (dataset_id, id))`,
  `CREATE INDEX IF NOT EXISTS ix_superstep_dataset_keys_row ON superstep_dataset_keys (dataset_id, row_id)`,
  `CREATE TABLE IF NOT EXISTS superstep_dataset_receipts (
    dataset_id VARCHAR(100) NOT NULL REFERENCES superstep_dataset_definitions (dataset_id),
    operation_id VARCHAR(128) NOT NULL,
    fingerprint VARCHAR(64) NOT NULL,
    result TEXT NOT NULL,
    created DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (dataset_id, operation_id))`,
  `CREATE TABLE IF NOT EXISTS superstep_dataset_edges (
    dataset_id VARCHAR(100) NOT NULL,
    row_id VARCHAR(32) NOT NULL,
    field VARCHAR(63) NOT NULL,
    target_dataset_id VARCHAR(100) NOT NULL,
    target_row_id VARCHAR(32) NOT NULL,
    PRIMARY KEY (dataset_id, row_id, field),
    CHECK (dataset_id <> target_dataset_id),
    FOREIGN KEY (dataset_id, row_id) REFERENCES superstep_dataset_rows (dataset_id, id),
    FOREIGN KEY (target_dataset_id, target_row_id) REFERENCES superstep_dataset_rows (dataset_id, id))`,
  `CREATE INDEX IF NOT EXISTS ix_superstep_dataset_edges_target ON superstep_dataset_edges (target_dataset_id, target_row_id)`,
];

const DATASET_ROW_SELECT = 'SELECT id, "values" AS payload, formula_errors, revision, created, updated FROM superstep_dataset_rows WHERE dataset_id = ?';

function storedJson(value: unknown, binding: string): Record<string, unknown> {
  if (typeof value === "string") {
    try { return JSON.parse(value) as Record<string, unknown>; }
    catch { datasetFail("DATASET_STORAGE_ERROR", { binding }); }
  }
  if (plainObject(value)) return value;
  datasetFail("DATASET_STORAGE_ERROR", { binding });
}

async function datasetStorageReady(connection: SqlConnection, binding: string, relations: boolean): Promise<void> {
  if (relations && !await connection.hasTable("superstep_dataset_edges")) datasetFail("DATASET_SETUP_REQUIRED", { binding });
  try {
    await connection.get('SELECT dataset_id FROM superstep_dataset_definitions LIMIT 1');
    await connection.get('SELECT formula_errors FROM superstep_dataset_rows LIMIT 1');
    await connection.get('SELECT dataset_id FROM superstep_dataset_keys LIMIT 1');
    await connection.get('SELECT created FROM superstep_dataset_receipts LIMIT 1');
  } catch {
    datasetFail("DATASET_SETUP_REQUIRED", { binding });
  }
}

async function datasetMigrateReceipts(connection: SqlConnection, backend: string, binding: string): Promise<void> {
  const postgres = backend === "postgresql";
  if (postgres) await connection.exec("LOCK TABLE superstep_dataset_receipts IN ACCESS EXCLUSIVE MODE");
  const columns = postgres
    ? await connection.all("SELECT attname AS name FROM pg_attribute WHERE attrelid = 'superstep_dataset_receipts'::regclass AND attnum > 0 AND NOT attisdropped")
    : await connection.all("PRAGMA table_info(superstep_dataset_receipts)");
  if (columns.some((column) => column.name === "created")) return;
  await connection.exec("ALTER TABLE superstep_dataset_receipts ADD COLUMN created DOUBLE PRECISION NOT NULL DEFAULT 0");
  const now = Date.now() / 1000;
  let anchor: unknown[] = [];
  while (true) {
    const predicate = anchor.length ? "WHERE (dataset_id, operation_id) > (?, ?)" : "";
    const batch = await connection.all(
      `SELECT dataset_id, operation_id, result FROM superstep_dataset_receipts ${predicate} ORDER BY dataset_id, operation_id LIMIT 200`, anchor,
    );
    if (!batch.length) return;
    for (const receipt of batch) {
      const old = storedJson(receipt.result, binding);
      const result = plainObject(old.row) ? { row_id: old.row.id, revision: old.row.revision, inserted: old.inserted } : old;
      await connection.run("UPDATE superstep_dataset_receipts SET result = ?, created = ? WHERE dataset_id = ? AND operation_id = ?",
        [datasetJson(result, true), now, receipt.dataset_id, receipt.operation_id]);
    }
    const last = batch[batch.length - 1];
    anchor = [last.dataset_id, last.operation_id];
  }
}

async function datasetExpireReceipts(connection: SqlConnection, datasetIdValue: string): Promise<void> {
  const setting = env("STUDIO_DATASET_RECEIPT_DAYS")?.trim() ?? "";
  const days = /^[-+]?\d+$/.test(setting) ? Math.max(1, Number(setting)) : 30;
  await connection.run("DELETE FROM superstep_dataset_receipts WHERE dataset_id = ? AND created < ?",
    [datasetIdValue, Date.now() / 1000 - days * 86400]);
}

async function datasetSchemasMatch(connection: SqlConnection, datasetIdValue: string, binding: string, contract: unknown): Promise<void> {
  const row = await connection.get("SELECT contract FROM superstep_dataset_definitions WHERE dataset_id = ?", [datasetIdValue]);
  if (!row) datasetFail("DATASET_SETUP_REQUIRED", { binding });
  const stored = storedJson(row.contract, binding);
  if (datasetJson(stored, true) !== datasetJson(contract, true)) {
    datasetFail("DATASET_BINDING_SCHEMA_MISMATCH", { binding });
  }
}

async function datasetLock(connection: SqlConnection, ids: Iterable<string>): Promise<void> {
  for (const id of [...new Set(ids)].sort()) {
    await connection.run("UPDATE superstep_dataset_definitions SET dataset_id = dataset_id WHERE dataset_id = ?", [id]);
  }
}

async function datasetRequireTarget(connection: SqlConnection, datasetIdValue: string, rowId: string | null): Promise<void> {
  if (rowId !== null && !await connection.get("SELECT id FROM superstep_dataset_rows WHERE dataset_id = ? AND id = ?", [datasetIdValue, rowId])) {
    datasetFail("DATASET_RELATION_TARGET_INVALID");
  }
}

async function datasetSetEdge(connection: SqlConnection, edge: Omit<DatasetEdge, "targetRowId"> & { targetRowId: string | null }): Promise<boolean> {
  const { datasetId, rowId, field, targetDatasetId, targetRowId } = edge;
  const key = [datasetId, rowId, field];
  const current = await connection.get(
    "SELECT target_row_id FROM superstep_dataset_edges WHERE dataset_id = ? AND row_id = ? AND field = ?", key,
  );
  if ((current?.target_row_id ?? null) === targetRowId) return false;
  if (targetRowId === null) {
    await connection.run("DELETE FROM superstep_dataset_edges WHERE dataset_id = ? AND row_id = ? AND field = ?", key);
  } else {
    await connection.run(
      `INSERT INTO superstep_dataset_edges (dataset_id, row_id, field, target_dataset_id, target_row_id) VALUES (?, ?, ?, ?, ?)
       ON CONFLICT (dataset_id, row_id, field) DO UPDATE SET target_row_id = excluded.target_row_id`,
      [...key, targetDatasetId, targetRowId],
    );
  }
  return true;
}

async function datasetRestoreSnapshot(connection: SqlConnection, datasetIdValue: string, binding: string,
  columns: Record<string, DatasetColumn>, programs: DatasetFormula[]): Promise<DatasetEdge[]> {
  const path = resolve(dirname(fileURLToPath(import.meta.url)), "dataset-snapshots.json");
  if (!existsSync(path)) return [];
  let document: { snapshots?: unknown };
  try { document = JSON.parse(readFileSync(path, "utf8")) as { snapshots?: unknown }; }
  catch { datasetFail("DATASET_SNAPSHOT_INVALID", { binding }); }
  if (!plainObject(document) || !Array.isArray(document.snapshots)) datasetFail("DATASET_SNAPSHOT_INVALID", { binding });
  const chosen = document.snapshots.find((item) => plainObject(item) && item.binding === binding) as { binding?: string; contract?: unknown; rows?: unknown } | undefined;
  if (!chosen) return [];
  const contract = datasetContract(binding);
  if (!plainObject(chosen.contract) || datasetJson(chosen.contract, true) !== datasetJson(contract, true)) {
    datasetFail("DATASET_BINDING_SCHEMA_MISMATCH", { binding });
  }
  if (!Array.isArray(chosen.rows)) datasetFail("DATASET_SNAPSHOT_INVALID", { binding });
  if (chosen.rows.length > DATASET_MAX_SNAPSHOT_ROWS) datasetFail("DATASET_SNAPSHOT_TOO_LARGE", { max: DATASET_MAX_SNAPSHOT_ROWS });
  const prepared: { id: string; values: Record<string, unknown>; errors: Record<string, string> | null;
    created: number; updated: number; links: DatasetEdge[] }[] = [];
  for (const item of chosen.rows) {
    if (!plainObject(item) || typeof item.id !== "string" || !/^[a-f0-9]{32}$/.test(item.id) || !plainObject(item.values)) {
      datasetFail("DATASET_SNAPSHOT_INVALID", { binding });
    }
    if (Object.keys(item.values).some((key) => !columns[key])) datasetFail("DATASET_BINDING_SCHEMA_MISMATCH", { binding });
    const stored: Record<string, unknown> = {};
    const links: DatasetEdge[] = [];
    try {
      for (const [field, column] of Object.entries(columns)) {
        if (column.formula != null || DATASET_TIME_KINDS.has(column.kind)) continue;
        const value = datasetNormalize(column, Object.hasOwn(item.values, field) ? item.values[field] : column.default, column.required);
        if (column.kind === "relation") {
          if (typeof value === "string") links.push({
            datasetId: datasetIdValue, rowId: item.id, field, targetDatasetId: datasetTargetId(column), targetRowId: value,
          });
        } else {
          stored[field] = value;
        }
      }
    } catch (error) {
      if (error instanceof Error && error.message.startsWith("DATASET_")) datasetFail("DATASET_BINDING_SCHEMA_MISMATCH", { binding });
      throw error;
    }
    const errors = materializeDatasetFormulas(programs, stored);
    if (datasetSize(stored) > DATASET_MAX_ROW_BYTES) datasetFail("DATASET_ROW_TOO_LARGE", { max: DATASET_MAX_ROW_BYTES });
    const now = Date.now() / 1000;
    const created = item.created ?? now;
    const updated = item.updated ?? now;
    if (typeof created !== "number" || typeof updated !== "number") datasetFail("DATASET_SNAPSHOT_INVALID", { binding });
    prepared.push({ id: item.id, values: stored, errors, created, updated, links });
  }
  const auto = Object.values(columns).filter(column => column.kind === "auto_number");
  const watermark = Math.max(0, ...prepared.flatMap(row => auto.map(column => Number(row.values[column.key] ?? 0))));
  if (watermark) await connection.run(
    "UPDATE superstep_dataset_definitions SET auto_number_counter = ? WHERE dataset_id = ? AND auto_number_counter < ?",
    [watermark, datasetIdValue, watermark],
  );
  const restored: DatasetEdge[] = [];
  for (const row of prepared) {
    const existing = await connection.get("SELECT id FROM superstep_dataset_rows WHERE dataset_id = ? AND id = ?", [datasetIdValue, row.id]);
    if (existing) continue;
    const count = Number((await connection.get("SELECT COUNT(*) AS n FROM superstep_dataset_rows WHERE dataset_id = ?", [datasetIdValue]))?.n ?? 0);
    if (count >= DATASET_MAX_ROWS) datasetFail("DATASET_ROW_LIMIT", { max: DATASET_MAX_ROWS });
    await connection.run(
      'INSERT INTO superstep_dataset_rows (dataset_id, id, "values", formula_errors, revision, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?)',
      [datasetIdValue, row.id, datasetJson(row.values, false), row.errors && datasetJson(row.errors, false), 1, row.created, row.updated],
    );
    for (const [field, column] of Object.entries(columns)) {
      if (!column.unique || row.values[field] === null || row.values[field] === undefined) continue;
      try {
        await connection.run(
          "INSERT INTO superstep_dataset_keys (dataset_id, field, digest, row_id) VALUES (?, ?, ?, ?)",
          [datasetIdValue, field, datasetDigest(row.values[field]), row.id],
        );
      } catch (error) {
        if (isUniqueViolation(error)) datasetFail("DATASET_UNIQUE_CONFLICT");
        throw error;
      }
    }
    restored.push(...row.links);
  }
  return restored;
}

export async function setupDatasets(create: boolean): Promise<void> {
  for (const group of datasetStorageGroups(Object.keys(DATASET_BINDINGS), create)) {
    const { backend, ids } = group;
    const binding = [...ids.keys()][0];
    const contracts = new Map([...ids.keys()].map(name => [name, datasetLocalContract(name, ids)]));
    const connection = await openDataset(binding, group);
    try {
      await connection.transaction(create, async () => {
        if (create) {
          for (const statement of DATASET_DDL) await connection.exec(statement);
          if (backend === "postgresql") {
            await connection.exec("ALTER TABLE superstep_dataset_definitions ADD COLUMN IF NOT EXISTS auto_number_counter BIGINT NOT NULL DEFAULT 0");
          } else if (!(await connection.all("PRAGMA table_info(superstep_dataset_definitions)")).some(col => col.name === "auto_number_counter")) {
            await connection.exec("ALTER TABLE superstep_dataset_definitions ADD COLUMN auto_number_counter BIGINT NOT NULL DEFAULT 0");
          }
          await datasetMigrateReceipts(connection, backend, binding);
          if (backend === "postgresql") {
            await connection.exec("ALTER TABLE superstep_dataset_rows ADD COLUMN IF NOT EXISTS formula_errors JSON");
          } else if (!(await connection.all("PRAGMA table_info(superstep_dataset_rows)")).some(column => column.name === "formula_errors")) {
            await connection.exec("ALTER TABLE superstep_dataset_rows ADD COLUMN formula_errors JSON");
          }
          for (const name of [...ids.keys()].sort((left, right) => compareText(ids.get(left)!, ids.get(right)!))) {
            await connection.run(
              `INSERT INTO superstep_dataset_definitions (dataset_id, contract) VALUES (?, ?)
               ON CONFLICT (dataset_id) DO NOTHING`,
              [ids.get(name), datasetJson(contracts.get(name), true)],
            );
          }
          await datasetLock(connection, ids.values());
        } else {
          const relations = [...ids.keys()].some(name => datasetRelationTargets(name).size > 0);
          await datasetStorageReady(connection, binding, relations);
        }
        const links: DatasetEdge[] = [];
        for (const [name, id] of ids) {
          const contract = contracts.get(name)!;
          await datasetSchemasMatch(connection, id, name, contract);
          const programs = datasetFormulaProgram(name, contract.columns);
          if (create) links.push(...await datasetRestoreSnapshot(connection, id, name, contract.columns, programs));
        }
        // Restore all selected rows before linking them, including cyclic dependencies.
        for (const edge of links) {
          await datasetRequireTarget(connection, edge.targetDatasetId, edge.targetRowId);
          await datasetSetEdge(connection, edge);
        }
      });
    } catch (error) {
      if (error instanceof Error && error.message.startsWith("DATASET_")) throw error;
      datasetFail("DATASET_STORAGE_ERROR", { binding });
    } finally {
      await connection.close();
    }
  }
}

function datasetColumn(columns: Record<string, DatasetColumn>, field: string): DatasetColumn {
  const column = columns[field];
  if (!column) datasetFail("DATASET_COLUMN_NOT_FOUND", { field });
  return column;
}

function datasetNormalize(column: DatasetColumn, value: unknown, required: boolean, validateRule = true): unknown {
  const normalized = datasetNormalizeType(column, value, required);
  const rule = validateRule && column.validation_rules;
  if (rule && normalized !== null) {
    const text = typeof normalized === "string" ? normalized : "";
    const size = [...text].length;
    if ((rule.min_length !== undefined && size < rule.min_length) || (rule.max_length !== undefined && size > rule.max_length)
        || (rule.integer && !Number.isInteger(normalized))
        || (rule.domains && !rule.domains.includes(text.slice(text.lastIndexOf("@") + 1)))
        || (rule.min !== undefined && compareValue(column.kind, normalized, rule.min) < 0)
        || (rule.max !== undefined && compareValue(column.kind, normalized, rule.max) > 0)) {
      datasetFail("DATASET_COLUMN_RULE_VIOLATION", { field: column.key });
    }
  }
  return normalized;
}

function datasetNormalizeType(column: DatasetColumn, value: unknown, required: boolean): unknown {
  if (value === null && !required) return null;
  if (column.kind === "multi_select" && Array.isArray(value)) {
    if (!value.length && !required) return null;
    if (value.length && new Set(value).size === value.length && value.every(item => typeof item === "string" && column.options.includes(item))) {
      return column.options.filter(option => value.includes(option));
    }
  }
  if (column.kind === "auto_number" && typeof value === "number" && Number.isSafeInteger(value) && value > 0) return value;
  if (column.kind === "boolean" && typeof value === "boolean") return value;
  if (column.kind === "number" && typeof value === "number" && Number.isFinite(value) && Math.abs(value) <= DATASET_MAX_SAFE_INTEGER) {
    return value;
  }
  if (typeof value === "string" && !DATASET_INVALID_TEXT.test(value)) {
    if (column.kind === "relation" && /^[a-f0-9]{32}$/.test(value)) return value;
    if ((column.kind === "text" || column.kind === "long_text") && [...value].length <= DATASET_MAX_TEXT) return value;
    if (column.kind === "url" && value.length <= 2048 && /^https?:\/\//i.test(value) && !/[\s\u0000-\u001f\u007f\\]/u.test(value)) {
      try {
        const url = new URL(value);
        if (url.hostname && !url.username && !url.password) return value;
      } catch { /* Report invalid field below. */ }
    }
    if (column.kind === "select" && column.options.includes(value)) return value;
    if (column.kind === "email") {
      const email = value.trim();
      if (email.length <= 254 && DATASET_EMAIL.test(email)) return email.toLowerCase();
    }
    if (column.kind === "date" && DATASET_DATE.test(value)) {
      const [year, month, day] = value.split("-").map(Number);
      const date = new Date(Date.UTC(year, month - 1, day));
      if (date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day) return value;
    }
    if ((column.kind === "datetime" || DATASET_TIME_KINDS.has(column.kind)) && DATASET_DATETIME.test(value)) {
      const parsed = new Date(value);
      if (!Number.isNaN(parsed.getTime())) return parsed.toISOString();
    }
  }
  datasetFail("DATASET_VALUE_INVALID", { field: column.key, kind: column.kind });
}

function filterOperators(kind: string): string[] {
  if (kind === "multi_select") return ["contains_any", "contains_all", "is_null"];
  if (kind === "boolean") return ["eq", "ne", "is_null", "not_null", "in", "not_in"];
  if (kind === "relation") return ["eq", "ne", "is_null", "not_null"];
  const operators = ["eq", "ne", "lt", "lte", "gt", "gte", "is_null", "not_null", "in", "not_in"];
  if (DATASET_TEXT_KINDS.has(kind)) operators.splice(6, 0, "contains", "not_contains");
  return operators;
}

function compareText(left: string, right: string): number {
  const encoder = new TextEncoder();
  const a = encoder.encode(left);
  const b = encoder.encode(right);
  const length = Math.min(a.length, b.length);
  for (let index = 0; index < length; index++) {
    if (a[index] !== b[index]) return a[index] < b[index] ? -1 : 1;
  }
  return a.length === b.length ? 0 : a.length < b.length ? -1 : 1;
}

function compareValue(kind: string, left: unknown, right: unknown): number {
  if (kind === "number" || kind === "auto_number") return Number(left) < Number(right) ? -1 : Number(left) > Number(right) ? 1 : 0;
  if (kind === "boolean") return Number(left) - Number(right);
  return compareText(String(left), String(right));
}

function valuesEqual(kind: string, left: unknown, right: unknown): boolean {
  if (kind === "number" || kind === "auto_number") return Number(left) === Number(right);
  return Array.isArray(left) && Array.isArray(right) ? datasetJson(left, true) === datasetJson(right, true) : left === right;
}

function rowValue(row: SqlRow, values: Record<string, unknown>, column: DatasetColumn): unknown {
  if (column.kind === "relation") return plainObject(row.links) ? row.links[column.key] ?? null : null;
  if (DATASET_TIME_KINDS.has(column.kind)) {
    const stamp = Number(column.kind === "created_time" ? row.created : row.updated);
    return new Date(Math.floor(stamp * 1000)).toISOString();
  }
  return values[column.key] ?? null;
}

function datasetRow(row: SqlRow, fields: string[], binding: string): Record<string, unknown> {
  const values = storedJson(row.payload ?? row.values, binding);
  const projected: Record<string, unknown> = {};
  const columns = datasetContract(binding).columns;
  for (const field of fields) projected[field] = rowValue(row, values, columns[field]);
  const diagnostics = row.formula_errors == null ? {} : storedJson(row.formula_errors, binding);
  const errors = Object.fromEntries(fields.filter(field => Object.hasOwn(diagnostics, field)).map(field => [field, diagnostics[field]]));
  return {
    id: String(row.id),
    revision: Number(row.revision),
    created: Number(row.created),
    updated: Number(row.updated),
    values: projected,
    ...(Object.keys(errors).length ? { formula_errors: errors } : {}),
  };
}

'''
