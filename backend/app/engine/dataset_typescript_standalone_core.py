"""Standalone TypeScript Dataset contracts, formulas, and connection helpers."""

STANDALONE_CORE = r'''
// --- Standalone Dataset storage -------------------------------------------------------------------------------
// SQLite uses node:sqlite (Node 22.13+, or Node 22 with --experimental-sqlite; Deno 2.2+). PostgreSQL uses pg.
const DATASET_OPERATION_INPUTS: Record<string, string[]> = __OPERATION_INPUTS__;
const DATASET_COLUMN_KEY = /^[a-z][a-z0-9_]{0,62}$/;
const DATASET_DATE = /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/;
const DATASET_DATETIME = /^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,3})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])$/;
const DATASET_EMAIL = /^[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+$/;
const DATASET_INVALID_TEXT = /[\u0000\ud800-\udfff]/u;
const DATASET_TEXT_KINDS = new Set(["text", "long_text", "url", "email", "select"]);
const DATASET_TIME_KINDS = new Set(["created_time", "updated_time"]);
const DATASET_READ_ONLY = new Set([...DATASET_TIME_KINDS, "auto_number"]);

const DATASET_MAX_TEXT = 16384;
const DATASET_MAX_SAFE_INTEGER = Number.MAX_SAFE_INTEGER;
const DATASET_MAX_ROW_BYTES = 65536;
const DATASET_MAX_PAGE_BYTES = 1048576;
const DATASET_MAX_ROWS = 25000;
const DATASET_MAX_SNAPSHOT_ROWS = __SNAPSHOT_MAX_ROWS__;

interface DatasetColumn {
  key: string;
  kind: string;
  required: boolean;
  unique: boolean;
  default: unknown;
  options: string[];
  formula?: DatasetFormulaDefinition;
  relation?: { target_binding?: string; target_dataset_id?: string; display_key: string };
  validation_rules?: { min_length?: number; max_length?: number; min?: number | string; max?: number | string; integer?: boolean; domains?: string[] };
}

interface DatasetFormulaDefinition { version: number; expression: string; }
type DatasetFormulaValue = string | number | boolean | null;
interface DatasetFormulaExpression {
  op: string;
  kind: "number" | "text" | "boolean";
  args: DatasetFormulaExpression[];
  value: DatasetFormulaValue;
}

interface DatasetFormula {
  key: string;
  definition: DatasetFormulaDefinition;
  expression: DatasetFormulaExpression;
}

interface DatasetFilter {
  field: string;
  op: string;
  value: unknown;
}

interface DatasetFilterGroup { conjunction: "and" | "or"; children: FilterNode[]; }
type FilterNode = DatasetFilter | DatasetFilterGroup;

interface DatasetSort {
  field: string;
  descending: boolean;
}

interface DatasetQuery {
  filters: FilterNode[];
  filterMode: "and" | "or";
  search: string | null;
  sorts: DatasetSort[];
  limit: number;
  offset: number;
}

interface SqlRow {
  [key: string]: unknown;
}

interface SqliteStatement {
  get(...params: unknown[]): SqlRow | undefined;
  all(...params: unknown[]): SqlRow[];
  run(...params: unknown[]): unknown;
}

interface SqliteDatabase {
  exec(sql: string): void;
  prepare(sql: string): SqliteStatement;
  close(): void;
}

interface PgClient {
  connect(): Promise<void>;
  query(sql: string, params?: unknown[]): Promise<{ rows: SqlRow[] }>;
  end(): Promise<void>;
}

type LocalDatasetBackend = "sqlite" | "postgresql";
type LocalDatasetGroup = { backend: LocalDatasetBackend; location: string; ids: Map<string, string> };
type DatasetEdge = { datasetId: string; rowId: string; field: string; targetDatasetId: string; targetRowId: string };

interface SqlConnection {
  exec(sql: string): Promise<void>;
  get(sql: string, params?: unknown[]): Promise<SqlRow | undefined>;
  all(sql: string, params?: unknown[]): Promise<SqlRow[]>;
  run(sql: string, params?: unknown[]): Promise<void>;
  hasTable(name: string): Promise<boolean>;
  transaction<T>(write: boolean, body: () => Promise<T>): Promise<T>;
  close(): Promise<void>;
}

function datasetFail(code: string, details: Record<string, string | number> = {}): never {
  const extra = Object.entries(details).map(([key, value]) => `${key}=${value}`).join(", ");
  throw new Error(extra ? `${code}: ${extra}` : code);
}

function datasetCliArgs(): string[] {
  const runtime = globalThis as { Deno?: { args?: string[] }; process?: { argv?: string[] } };
  if (Array.isArray(runtime.Deno?.args)) return runtime.Deno.args;
  return Array.isArray(runtime.process?.argv) ? runtime.process.argv.slice(2) : [];
}

function datasetSetupRequested(): boolean {
  const args = datasetCliArgs();
  return args.length === 1 && args[0] === "--setup-datasets";
}

function datasetIsMain(): boolean {
  const meta = import.meta as { url: string; main?: boolean };
  if (typeof meta.main === "boolean") return meta.main;
  const runtime = globalThis as { process?: { argv?: string[] } };
  const entrypoint = runtime.process?.argv?.[1];
  if (!entrypoint) return false;
  try { return realpathSync(entrypoint) === fileURLToPath(meta.url); }
  catch { return false; }
}

function pyString(value: string): string {
  return JSON.stringify(value).replace(/[\u007f-\uffff]/g, (char) => `\\u${char.charCodeAt(0).toString(16).padStart(4, "0")}`);
}

function datasetJson(value: unknown, sort: boolean): string {
  if (value === null) return "null";
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "number") {
    if (!Number.isFinite(value)) datasetFail("DATASET_VALUE_INVALID");
    return Number.isInteger(value) ? String(value) : JSON.stringify(value);
  }
  if (typeof value === "string") return pyString(value);
  if (Array.isArray(value)) return `[${value.map((item) => datasetJson(item, sort)).join(",")}]`;
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    const keys = Object.keys(record);
    if (sort) keys.sort();
    return `{${keys.map((key) => `${pyString(key)}:${datasetJson(record[key], sort)}`).join(",")}}`;
  }
  datasetFail("DATASET_VALUE_INVALID");
}

function datasetDigest(value: unknown): string {
  return createHash("sha256").update(datasetJson(value, false)).digest("hex");
}

function writeFingerprint(value: unknown): string {
  return createHash("sha256").update(datasetJson(value, true)).digest("hex");
}

function datasetSize(value: unknown): number {
  return new TextEncoder().encode(datasetJson(value, false)).length;
}

function plainObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function datasetColumns(binding: string): DatasetColumn[] {
  const columns = DATASET_BINDINGS[binding]?.columns;
  if (!Array.isArray(columns)) datasetFail("DATASET_BINDING_MISSING", { binding });
  return columns as DatasetColumn[];
}

function datasetContract(binding: string): { version: number; columns: Record<string, DatasetColumn> } {
  const columns: Record<string, DatasetColumn> = {};
  for (const column of datasetColumns(binding)) {
    columns[column.key] = { ...column, options: [...(column.options ?? [])].sort() };
  }
  return { version: 1, columns };
}

function datasetFormulaProgram(binding: string, columns: Record<string, DatasetColumn>): DatasetFormula[] {
  const programs = DATASET_FORMULAS[binding] ?? [];
  const computed = Object.values(columns).filter(column => column.formula != null);
  if (programs.length !== computed.length || programs.some(program => {
    const formula = columns[program.key]?.formula;
    return formula?.version !== 1 || formula.expression !== program.definition.expression;
  })) {
    datasetFail("DATASET_BINDING_SCHEMA_MISMATCH", { binding });
  }
  return programs;
}

class DatasetFormulaCellError extends Error {}

function formulaNumber(value: unknown): number {
  if (typeof value !== "number") throw new DatasetFormulaCellError("invalid_input");
  if (!Number.isFinite(value) || Math.abs(value) > DATASET_MAX_SAFE_INTEGER) {
    throw new DatasetFormulaCellError("numeric_range");
  }
  return value === 0 ? 0 : value;
}

function formulaText(value: unknown): string {
  if (typeof value !== "string" || DATASET_INVALID_TEXT.test(value)) {
    throw new DatasetFormulaCellError("invalid_input");
  }
  if ([...value].length > DATASET_MAX_TEXT) throw new DatasetFormulaCellError("text_length");
  return value;
}

function evaluateDatasetFormula(node: DatasetFormulaExpression, values: Record<string, unknown>,
  errors: Record<string, string>): DatasetFormulaValue {
  if (node.op === "literal") return node.value;
  if (node.op === "field") {
    const key = node.value as string;
    if (Object.hasOwn(errors, key)) throw new DatasetFormulaCellError("dependency");
    const value = Object.hasOwn(values, key) ? values[key] : null;
    if (value == null) return null;
    if (node.kind === "number") return formulaNumber(value);
    if (node.kind === "text") return formulaText(value);
    if (typeof value === "boolean") return value;
    throw new DatasetFormulaCellError("invalid_input");
  }

  const left = evaluateDatasetFormula(node.args[0], values, errors);
  if (node.op === "if") {
    return left === null ? null : evaluateDatasetFormula(node.args[left ? 1 : 2], values, errors);
  }
  if (node.op === "positive" || node.op === "negative") {
    return left === null ? null : formulaNumber(node.op === "positive" ? left : -(left as number));
  }
  const right = evaluateDatasetFormula(node.args[1], values, errors);
  if (left === null || right === null) return null;
  if (node.op === "==") return left === right;
  if (node.op === "!=") return left !== right;
  if (node.op === "&") return formulaText((left as string) + (right as string));

  const a = left as number;
  const b = right as number;
  switch (node.op) {
    case "<": return a < b;
    case "<=": return a <= b;
    case ">": return a > b;
    case ">=": return a >= b;
    case "+": return formulaNumber(a + b);
    case "-": return formulaNumber(a - b);
    case "*": return formulaNumber(a * b);
    case "/":
      if (b === 0) throw new DatasetFormulaCellError("division_by_zero");
      return formulaNumber(a / b);
    default: throw new Error("Invalid compiled Dataset Formula");
  }
}

function materializeDatasetFormulas(programs: DatasetFormula[], values: Record<string, unknown>): Record<string, string> | null {
  const errors: Record<string, string> = {};
  for (const program of programs) {
    try {
      values[program.key] = evaluateDatasetFormula(program.expression, values, errors);
    } catch (error) {
      if (!(error instanceof DatasetFormulaCellError)) throw error;
      values[program.key] = null;
      errors[program.key] = error.message;
    }
  }
  return Object.keys(errors).length ? errors : null;
}

function datasetReadOnly(column: DatasetColumn): boolean {
  return column.formula != null || DATASET_READ_ONLY.has(column.kind);
}

function datasetBackend(binding: string): "superstep" | LocalDatasetBackend {
  const setting = `${binding}_BACKEND`;
  const backend = env(setting);
  if (!backend) datasetFail("DATASET_BINDING_MISSING", { setting, choices: "superstep, sqlite, postgresql" });
  if (backend !== "superstep" && backend !== "sqlite" && backend !== "postgresql") {
    datasetFail("DATASET_BINDING_INVALID", { setting, choices: "superstep, sqlite, postgresql" });
  }
  return backend;
}

function datasetId(binding: string): string {
  const value = env(`${binding}_ID`) ?? "";
  if (!/^[A-Za-z0-9_-]{1,100}$/.test(value)) datasetFail("DATASET_BINDING_INVALID", { setting: `${binding}_ID` });
  return value;
}

function sqlitePath(binding: string, setup: boolean): string {
  const setting = `${binding}_SQLITE_PATH`;
  const configured = env(setting);
  if (!configured || configured === ":memory:") datasetFail("DATASET_BINDING_MISSING", { setting });
  const expanded = configured === "~" || configured.startsWith("~/") ? `${homedir()}${configured.slice(1)}` : configured;
  const path = resolve(expanded);
  try {
    if (existsSync(path)) return realpathSync(path);
    if (!setup) datasetFail("DATASET_SETUP_REQUIRED", { binding });
    const directory = dirname(path);
    return existsSync(directory) ? resolve(realpathSync(directory), basename(path)) : path;
  } catch (error) {
    if (error instanceof Error && error.message.startsWith("DATASET_")) throw error;
    datasetFail("DATASET_STORAGE_ERROR", { binding });
  }
}

function postgresUrl(binding: string): string {
  const setting = `${binding}_POSTGRES_DSN`;
  const dsn = env(setting);
  if (!dsn) datasetFail("DATASET_BINDING_MISSING", { setting });
  const rewritten = dsn.replace(/^postgres(?:ql)?(?:\+[A-Za-z0-9]+)?:/i, "postgresql:");
  let url: URL;
  try { url = new URL(rewritten); }
  catch { datasetFail("DATASET_BINDING_INVALID", { setting }); }
  if (url.protocol !== "postgresql:" || url.pathname === "" || url.pathname === "/") {
    datasetFail("DATASET_BINDING_INVALID", { setting });
  }
  return url.href;
}

function pgSql(sql: string): string {
  let index = 0;
  return sql.replace(/\?/g, () => `$${++index}`);
}

// DatabaseSync can block the event loop while waiting for a writer in the same process.
const datasetSqliteTransactions = new Map<string, Promise<void>>();

async function openSqlite(binding: string, path: string): Promise<SqlConnection> {
  let DatabaseSync: new (location: string) => SqliteDatabase;
  try {
    DatabaseSync = (await import("node:sqlite") as { DatabaseSync: new (location: string) => SqliteDatabase }).DatabaseSync;
  } catch {
    datasetFail("DATASET_STORAGE_ERROR", { binding, requirement: "Node 22.13+ or Deno 2.2+" });
  }
  let db: SqliteDatabase;
  try {
    db = new DatabaseSync(path);
    db.exec("PRAGMA foreign_keys = ON");
    db.exec("PRAGMA busy_timeout = 10000");
  } catch {
    datasetFail("DATASET_STORAGE_ERROR", { binding });
  }
  return {
    async exec(sql) { db.exec(sql); },
    async get(sql, params = []) { return db.prepare(sql).get(...params); },
    async all(sql, params = []) { return db.prepare(sql).all(...params); },
    async run(sql, params = []) { db.prepare(sql).run(...params); },
    async hasTable(name) { return !!db.prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?").get(name); },
    async transaction(write, body) {
      const previous = datasetSqliteTransactions.get(path);
      let release!: () => void;
      const current = new Promise<void>(resolve => { release = resolve; });
      datasetSqliteTransactions.set(path, current);
      await previous;
      try {
        db.exec(write ? "BEGIN IMMEDIATE" : "BEGIN");
        try {
          const result = await body();
          db.exec("COMMIT");
          return result;
        } catch (error) {
          try { db.exec("ROLLBACK"); } catch { /* the failed statement already closed the transaction */ }
          throw error;
        }
      } finally {
        release();
        if (datasetSqliteTransactions.get(path) === current) datasetSqliteTransactions.delete(path);
      }
    },
    async close() { db.close(); },
  };
}

async function openPostgres(binding: string, connectionString: string): Promise<SqlConnection> {
  let Client: new (config: { connectionString: string; connectionTimeoutMillis: number }) => PgClient;
  try {
    const imported = await import("npm:pg@^8") as { default?: { Client: typeof Client }; Client?: typeof Client };
    const ctor = imported.default?.Client ?? imported.Client;
    if (!ctor) datasetFail("DATASET_STORAGE_ERROR", { binding });
    Client = ctor;
  } catch (error) {
    if (error instanceof Error && error.message.startsWith("DATASET_")) throw error;
    datasetFail("DATASET_STORAGE_ERROR", { binding });
  }
  const client = new Client({ connectionString, connectionTimeoutMillis: 10000 });
  try { await client.connect(); }
  catch { datasetFail("DATASET_STORAGE_ERROR", { binding }); }
  const query = async (sql: string, params: unknown[] = []) => client.query(pgSql(sql), params);
  return {
    async exec(sql) { await client.query(sql); },
    async get(sql, params = []) { return (await query(sql, params)).rows[0]; },
    async all(sql, params = []) { return (await query(sql, params)).rows; },
    async run(sql, params = []) { await query(sql, params); },
    async hasTable(name) { return (await query("SELECT to_regclass(?) AS name", [name])).rows[0]?.name != null; },
    async transaction(write, body) {
      await client.query(write ? "BEGIN" : "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY");
      try {
        const result = await body();
        await client.query("COMMIT");
        return result;
      } catch (error) {
        try { await client.query("ROLLBACK"); } catch { /* the connection is discarded by close() */ }
        throw error;
      }
    },
    async close() { await client.end(); },
  };
}

function datasetRelationTargets(binding: string): Set<string> {
  const targets = new Set<string>();
  for (const column of datasetColumns(binding)) {
    if (column.kind !== "relation") continue;
    const target = column.relation?.target_binding;
    if (!target || !Object.hasOwn(DATASET_BINDINGS, target)) datasetFail("DATASET_BINDING_INVALID", { setting: column.key });
    targets.add(target);
  }
  return targets;
}

function datasetDependencies(binding: string): Set<string> {
  const names = new Set([binding]);
  for (const name of names) for (const target of datasetRelationTargets(name)) names.add(target);
  return names;
}

function datasetStorageGroups(bindings: Iterable<string>, setup: boolean): LocalDatasetGroup[] {
  const backends = new Map([...bindings].map(binding => [binding, datasetBackend(binding)]));
  const groups = new Map<string, LocalDatasetGroup>();
  const locations = new Map<string, LocalDatasetGroup>();
  for (const [binding, backend] of backends) {
    const targets = datasetRelationTargets(binding);
    for (const target of targets) {
      if (backends.get(target) !== backend) datasetFail("DATASET_BINDING_INVALID", { setting: target });
    }
    if (backend === "superstep") {
      if (targets.size) datasetConnectedContract(binding, {}, false);
      continue;
    }
    const location = backend === "sqlite" ? sqlitePath(binding, setup) : postgresUrl(binding);
    const key = backend + ":" + location;
    const group = groups.get(key) ?? { backend, location, ids: new Map() };
    group.ids.set(binding, datasetId(binding));
    groups.set(key, group);
    locations.set(binding, group);
  }
  for (const [binding, group] of locations) {
    for (const target of datasetRelationTargets(binding)) {
      if (locations.get(target) !== group || group.ids.get(target) === group.ids.get(binding)) {
        datasetFail("DATASET_BINDING_INVALID", { setting: target });
      }
    }
  }
  return [...groups.values()];
}

function datasetLocalContract(binding: string, ids: Map<string, string>) {
  const contract = datasetContract(binding);
  for (const column of Object.values(contract.columns)) {
    const target = column.relation?.target_binding;
    if (!target) continue;
    const displayKey = column.relation!.display_key;
    const display = datasetContract(target).columns[displayKey];
    const id = ids.get(target);
    if (!id || !display || !DATASET_TEXT_KINDS.has(display.kind)) datasetFail("DATASET_BINDING_SCHEMA_MISMATCH", { binding: target });
    column.relation = { target_dataset_id: id, display_key: displayKey };
  }
  return contract;
}

function datasetTargetId(column: DatasetColumn): string {
  const id = column.relation?.target_dataset_id;
  if (!id) datasetFail("DATASET_BINDING_SCHEMA_MISMATCH", { field: column.key });
  return id;
}

'''
