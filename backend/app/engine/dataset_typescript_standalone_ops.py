"""Standalone TypeScript Dataset queries, writes, deletes, and entrypoint."""

STANDALONE_OPS = r'''function integerArg(value: unknown, name: string, min: number, max: number, fallback: number): number {
  if (value === undefined) return fallback;
  if (typeof value !== "number" || !Number.isInteger(value) || value < min || value > max) {
    datasetFail("DATASET_NODE_ARGUMENTS_INVALID", { field: name });
  }
  return value;
}

function parseQuery(argumentsValue: Record<string, unknown>, columns: Record<string, DatasetColumn>): DatasetQuery {
  const filters: FilterNode[] = [];
  let ruleCount = 0;
  function parseRule(value: unknown, tagged: boolean): DatasetFilter {
    if (!plainObject(value) || typeof value.field !== "string" || typeof value.op !== "string"
        || Object.keys(value).some(key => !["field", "op", "value", ...(tagged ? ["type"] : [])].includes(key))) {
      datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
    }
    const column = datasetColumn(columns, value.field);
    if (!filterOperators(column.kind).includes(value.op)) datasetFail("DATASET_FILTER_INVALID", { field: column.key });
    let operand: unknown = value.value ?? null;
    if (["is_null", "not_null"].includes(value.op)) {
      if (operand !== null) datasetFail("DATASET_FILTER_INVALID", { field: column.key });
    } else if (["contains", "not_contains"].includes(value.op)) {
      if (typeof operand !== "string" || !operand.length || [...operand].length > 120 || DATASET_INVALID_TEXT.test(operand)) {
        datasetFail("DATASET_FILTER_INVALID", { field: column.key });
      }
    } else if (["in", "not_in", "contains_any", "contains_all"].includes(value.op)) {
      if (!Array.isArray(operand) || !operand.length || operand.length > 50) datasetFail("DATASET_FILTER_INVALID", { field: column.key });
      operand = column.kind === "multi_select" ? datasetNormalize(column, operand, true, false)
        : operand.map(item => datasetNormalize(column, item, true, false));
    } else operand = datasetNormalize(column, operand, true, false);
    return { field: column.key, op: value.op, value: operand };
  }

  function parseGroup(value: unknown, depth: number): DatasetFilterGroup {
    if (depth > 3 || !plainObject(value) || value.type !== "group"
        || (value.conjunction !== "and" && value.conjunction !== "or") || Object.keys(value).length !== 3
        || !Array.isArray(value.children) || !value.children.length || value.children.length > 20) {
      datasetFail("DATASET_FILTER_INVALID");
    }
    const children = value.children.map(child => {
      if (plainObject(child) && child.type === "group") return parseGroup(child, depth + 1);
      if (!plainObject(child) || child.type !== "rule" || ++ruleCount > 20) datasetFail("DATASET_FILTER_INVALID");
      return parseRule(child, true);
    });
    return { conjunction: value.conjunction, children };
  }

  if (argumentsValue.filter_tree !== undefined && argumentsValue.filter_tree !== null) {
    if (Object.hasOwn(argumentsValue, "filters") || Object.hasOwn(argumentsValue, "filter_mode")) datasetFail("DATASET_FILTER_INVALID");
    filters.push(parseGroup(argumentsValue.filter_tree, 1));
  } else {
    const rawFilters = argumentsValue.filters ?? [];
    if (!Array.isArray(rawFilters) || rawFilters.length > 12) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
    filters.push(...rawFilters.map(rule => parseRule(rule, false)));
  }
  const sorts: DatasetSort[] = [];
  const rawSorts = argumentsValue.sorts ?? [];
  if (!Array.isArray(rawSorts) || rawSorts.length > 12) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  for (const rule of rawSorts) {
    if (!plainObject(rule) || typeof rule.field !== "string" || Object.keys(rule).some((key) => !["field", "descending"].includes(key))) {
      datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
    }
    if (rule.descending !== undefined && typeof rule.descending !== "boolean") datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
    if (!DATASET_COLUMN_KEY.test(rule.field) || !columns[rule.field]) datasetFail("DATASET_COLUMN_NOT_FOUND", { field: rule.field });
    sorts.push({ field: rule.field, descending: rule.descending === true });
  }
  const mode = argumentsValue.filter_mode ?? "and";
  if (mode !== "and" && mode !== "or") datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  const search = argumentsValue.search ?? null;
  if (search !== null && (typeof search !== "string" || search.length > 120)) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  return {
    filters,
    filterMode: mode,
    search,
    sorts,
    limit: integerArg(argumentsValue.limit, "limit", 1, 100, 50),
    offset: integerArg(argumentsValue.offset, "offset", 0, DATASET_MAX_ROWS, 0),
  };
}

function rowMatches(row: SqlRow, query: DatasetQuery, columns: Record<string, DatasetColumn>, keyHits: Map<string, Set<string>>, binding: string): boolean {
  const values = storedJson(row.payload ?? row.values, binding);
  function check(rule: FilterNode): boolean {
    if ("children" in rule) return rule.conjunction === "or" ? rule.children.some(check) : rule.children.every(check);
    const column = columns[rule.field];
    const current = rowValue(row, values, column);
    if (rule.op === "is_null" || rule.op === "not_null") return rule.op === "is_null" ? current === null : current !== null;
    if (rule.op === "contains" || rule.op === "not_contains") {
      const contains = typeof current === "string" && current.toLowerCase().includes((rule.value as string).toLowerCase());
      return rule.op === "contains" ? contains : !contains;
    }
    if (rule.op === "contains_any" || rule.op === "contains_all") {
      if (!Array.isArray(current)) return false;
      const options = rule.value as string[];
      return rule.op === "contains_any" ? options.some(item => current.includes(item)) : options.every(item => current.includes(item));
    }
    const expected = rule.value;
    const equal = (value: unknown) => column.unique && (rule.op === "eq" || rule.op === "in")
      ? keyHits.get(`${rule.field}:${datasetDigest(value)}`)?.has(String(row.id)) === true
      : current !== null && valuesEqual(column.kind, current, value);
    if (rule.op === "in" || rule.op === "not_in") {
      const included = (expected as unknown[]).some(equal);
      return rule.op === "in" ? included : !included;
    }
    if (rule.op === "eq" || rule.op === "ne") return rule.op === "eq" ? equal(expected) : !equal(expected);
    if (current === null) return false;
    const compared = compareValue(column.kind, current, expected);
    if (rule.op === "lt") return compared < 0;
    if (rule.op === "lte") return compared <= 0;
    if (rule.op === "gt") return compared > 0;
    return compared >= 0;
  }
  const checks = query.filters.map(check);
  if (checks.length && !(query.filterMode === "or" ? checks.some(Boolean) : checks.every(Boolean))) return false;
  if (query.search) {
    if (DATASET_INVALID_TEXT.test(query.search)) datasetFail("DATASET_FILTER_INVALID", { field: "search" });
    const terms = Object.values(columns).filter((column) => DATASET_TEXT_KINDS.has(column.kind));
    if (!terms.length) return false;
    if (!terms.some((column) => typeof values[column.key] === "string" && (values[column.key] as string).toLowerCase().includes(query.search!.toLowerCase()))) return false;
  }
  return true;
}

async function datasetLoadLinks(connection: SqlConnection, datasetIdValue: string, rows: SqlRow[], fields: string[]) {
  if (!rows.length || !fields.length) return;
  const byId = new Map(rows.map(row => [row.id, row]));
  const params: unknown[] = [datasetIdValue, ...fields];
  const rowPredicate = rows.length === 1 ? " AND row_id = ?" : "";
  if (rowPredicate) params.push(rows[0].id);
  const edges = await connection.all(
    `SELECT row_id, field, target_row_id FROM superstep_dataset_edges
     WHERE dataset_id = ? AND field IN (${fields.map(() => "?").join(", ")})${rowPredicate}`, params,
  );
  for (const edge of edges) {
    const row = byId.get(edge.row_id);
    if (!row) continue;
    if (!plainObject(row.links)) row.links = Object.create(null);
    (row.links as Record<string, unknown>)[String(edge.field)] = edge.target_row_id;
  }
}

async function datasetReadRow(connection: SqlConnection, datasetIdValue: string, rowId: unknown,
  fields: string[], columns: Record<string, DatasetColumn>): Promise<SqlRow | undefined> {
  const row = await connection.get(DATASET_ROW_SELECT + " AND id = ?", [datasetIdValue, rowId]);
  if (row) await datasetLoadLinks(connection, datasetIdValue, [row], fields.filter(field => columns[field].kind === "relation"));
  return row;
}

async function matchingRows(connection: SqlConnection, datasetIdValue: string, columns: Record<string, DatasetColumn>,
  query: DatasetQuery, fields: string[], binding: string) {
  const rows = await connection.all(DATASET_ROW_SELECT, [datasetIdValue]);
  const keyHits = new Map<string, Set<string>>();
  function flatten(nodes: FilterNode[]): DatasetFilter[] {
    return nodes.flatMap(item => "children" in item ? flatten(item.children) : [item]);
  }
  const filters = flatten(query.filters);
  const keys = new Set([...fields, ...filters.map(filter => filter.field), ...query.sorts.map(sort => sort.field)]);
  await datasetLoadLinks(connection, datasetIdValue, rows, [...keys].filter(field => columns[field].kind === "relation"));
  for (const rule of filters) {
    if (!columns[rule.field].unique || (rule.op !== "eq" && rule.op !== "in")) continue;
    for (const expected of rule.op === "in" ? rule.value as unknown[] : [rule.value]) {
      const digest = datasetDigest(expected);
      const hits = await connection.all(
        "SELECT row_id FROM superstep_dataset_keys WHERE dataset_id = ? AND field = ? AND digest = ?",
        [datasetIdValue, rule.field, digest],
      );
      keyHits.set(`${rule.field}:${digest}`, new Set(hits.map(hit => String(hit.row_id))));
    }
  }
  return rows.filter(row => rowMatches(row, query, columns, keyHits, binding));
}

async function datasetFind(connection: SqlConnection, datasetIdValue: string, columns: Record<string, DatasetColumn>, fields: string[], argumentsValue: Record<string, unknown>, binding: string): Promise<Record<string, unknown>> {
  const query = parseQuery(argumentsValue, columns);
  const matched = await matchingRows(connection, datasetIdValue, columns, query, fields, binding);
  matched.sort((left, right) => {
    const leftValues = storedJson(left.payload, binding);
    const rightValues = storedJson(right.payload, binding);
    for (const sort of query.sorts) {
      const column = datasetColumn(columns, sort.field);
      const a = rowValue(left, leftValues, column);
      const b = rowValue(right, rightValues, column);
      if (a === null || b === null) {
        if (a !== b) return a === null ? 1 : -1;
        continue;
      }
      const folded = typeof a === "string" && typeof b === "string" ? compareText(a.toLowerCase(), b.toLowerCase()) : 0;
      const compared = folded || compareValue(column.kind, a, b);
      if (compared !== 0) return sort.descending ? -compared : compared;
    }
    if (!query.sorts.length && Number(left.created) !== Number(right.created)) return Number(left.created) < Number(right.created) ? -1 : 1;
    return String(left.id) < String(right.id) ? -1 : String(left.id) > String(right.id) ? 1 : 0;
  });
  const items: Record<string, unknown>[] = [];
  let remaining = DATASET_MAX_PAGE_BYTES;
  for (const row of matched.slice(query.offset)) {
    if (items.length === query.limit) return { items, next_offset: query.offset + items.length, schema_revision: 1 };
    const item = datasetRow(row, fields, binding);
    remaining -= datasetSize(item);
    if (remaining < 0) return { items, next_offset: query.offset + items.length, schema_revision: 1 };
    items.push(item);
  }
  return { items, next_offset: null, schema_revision: 1 };
}

async function datasetAggregate(connection: SqlConnection, datasetIdValue: string, columns: Record<string, DatasetColumn>, fields: string[], args: Record<string, unknown>, binding: string) {
  const groupBy = args.group_by ?? null;
  if (groupBy !== null && (typeof groupBy !== "string" || !fields.includes(groupBy))) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  if (!plainObject(args.summaries) || !Object.keys(args.summaries).length) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  const functions = new Map<string, string>();
  for (const [field, op] of Object.entries(args.summaries)) {
    if (!fields.includes(field)) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
    const kind = columns[field].kind;
    const supported = ["count", "empty_count", "empty_percent", "unique_count"];
    if (kind === "number" || kind === "auto_number") supported.push("sum", "avg", "min", "max");
    if (kind === "date" || kind === "datetime" || DATASET_TIME_KINDS.has(kind)) supported.push("min", "max");
    if (typeof op !== "string" || !supported.includes(op)) datasetFail("DATASET_SUMMARY_INVALID", { field });
    functions.set(field, op);
  }
  const query = parseQuery(args, columns);
  const rows = await matchingRows(connection, datasetIdValue, columns, query, fields, binding);
  const groups = new Map<string, { group: unknown; rows: SqlRow[] }>();
  if (groupBy === null) groups.set("null", { group: null, rows });
  else for (const row of rows) {
    const value = rowValue(row, storedJson(row.payload, binding), columns[groupBy]);
    const key = datasetJson(value, true);
    if (!groups.has(key)) groups.set(key, { group: value, rows: [] });
    groups.get(key)!.rows.push(row);
  }
  const ordered = [...groups.values()].sort((left, right) => right.rows.length - left.rows.length
    || (left.group === null ? Number(right.group !== null) : right.group === null ? -1
      : compareValue(columns[groupBy!].kind, left.group, right.group)));
  return {
    group_by: groupBy,
    truncated: ordered.length > 20,
    groups: ordered.slice(0, 20).map(({ group, rows }) => ({
      group,
      total: rows.length,
      values: Object.fromEntries([...functions].map(([field, op]) => {
        const column = columns[field];
        const values = rows.map(row => rowValue(row, storedJson(row.payload, binding), column)).filter(value => value !== null);
        const empty = rows.length - values.length;
        if (op === "count") return [field, values.length];
        if (op === "empty_count") return [field, empty];
        if (op === "empty_percent") return [field, rows.length ? 100 * empty / rows.length : null];
        if (op === "unique_count") return [field, new Set(values.map(value => datasetJson(value, true))).size];
        if (!values.length) return [field, null];
        if (op === "sum" || op === "avg") {
          const sum = values.reduce<number>((total, value) => total + Number(value), 0);
          return [field, op === "avg" ? sum / values.length : sum];
        }
        return [field, values.slice(1).reduce((result, value) => {
          const order = compareValue(column.kind, value, result);
          return (op === "min" ? order < 0 : order > 0) ? value : result;
        }, values[0])];
      })),
    })),
  };
}


function isUniqueViolation(error: unknown): boolean {
  const code = (error as { code?: string }).code;
  const message = error instanceof Error ? error.message : String(error);
  return code === "23505" || /UNIQUE constraint failed|duplicate key value/i.test(message);
}

async function datasetWrite(connection: SqlConnection, datasetIdValue: string, columns: Record<string, DatasetColumn>,
  operation: string, fields: string[], argumentsValue: Record<string, unknown>, operationId: string, binding: string,
  programs: DatasetFormula[]): Promise<Record<string, unknown>> {
  if (!/^[A-Za-z0-9_.:-]{1,128}$/.test(operationId)) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  const allowed = operation === "upsert_row" ? ["values", "key"] : ["values"];
  if (Object.keys(argumentsValue).some((key) => !allowed.includes(key)) || !plainObject(argumentsValue.values)) {
    datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  }
  if (Object.keys(argumentsValue.values).length > 100) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  const incoming: Record<string, unknown> = {};
  const links = new Map<string, string | null>();
  for (const [key, value] of Object.entries(argumentsValue.values)) {
    const column = datasetColumn(columns, key);
    if (datasetReadOnly(column)) datasetFail("DATASET_COLUMN_READ_ONLY", { field: key });
    const normalized = datasetNormalize(column, value, column.required);
    if (column.kind === "relation") links.set(key, typeof normalized === "string" ? normalized : null);
    else incoming[key] = normalized;
  }
  const key = operation === "upsert_row" ? argumentsValue.key : null;
  if (operation === "upsert_row" && (typeof key !== "string" || !datasetColumn(columns, key).unique || incoming[key] === null || incoming[key] === undefined)) {
    datasetFail("DATASET_UPSERT_KEY_INVALID", { field: String(key) });
  }
  const fingerprint = writeFingerprint({
    arguments: operation === "upsert_row"
      ? { key, schema_revision: null, values: argumentsValue.values }
      : { schema_revision: null, values: argumentsValue.values },
    fields,
    operation,
  });
  const previous = await connection.get(
    "SELECT fingerprint, result FROM superstep_dataset_receipts WHERE dataset_id = ? AND operation_id = ?",
    [datasetIdValue, operationId],
  );
  if (previous) {
    if (previous.fingerprint !== fingerprint) datasetFail("DATASET_RECEIPT_CONFLICT");
    const result = storedJson(previous.result, binding);
    const current = await datasetReadRow(connection, datasetIdValue, result.row_id, fields, columns);
    const row = current && fields.length ? datasetRow(current, fields, binding)
      : { id: result.row_id, revision: current ? Number(current.revision) : result.revision };
    return { row, inserted: result.inserted };
  }
  for (const [field, targetRowId] of links) {
    await datasetRequireTarget(connection, datasetTargetId(columns[field]), targetRowId);
  }
  let existing: SqlRow | undefined;
  if (typeof key === "string") {
    const hit = await connection.get(
      "SELECT row_id FROM superstep_dataset_keys WHERE dataset_id = ? AND field = ? AND digest = ?",
      [datasetIdValue, key, datasetDigest(incoming[key])],
    );
    if (hit) {
      existing = await connection.get(
        DATASET_ROW_SELECT + " AND id = ?",
        [datasetIdValue, hit.row_id],
      );
    }
  }
  let rowValues: Record<string, unknown>;
  if (!existing) {
    const count = Number((await connection.get("SELECT COUNT(*) AS n FROM superstep_dataset_rows WHERE dataset_id = ?", [datasetIdValue]))?.n ?? 0);
    if (count >= DATASET_MAX_ROWS) datasetFail("DATASET_ROW_LIMIT", { max: DATASET_MAX_ROWS });
    rowValues = {};
    const autoColumns = Object.values(columns).filter(column => column.kind === "auto_number");
    if (autoColumns.length) {
      const counter = await connection.get(
        "UPDATE superstep_dataset_definitions SET auto_number_counter = auto_number_counter + 1 WHERE dataset_id = ? RETURNING auto_number_counter",
        [datasetIdValue],
      );
      for (const column of autoColumns) rowValues[column.key] = Number(counter?.auto_number_counter);
    }
    for (const [field, column] of Object.entries(columns)) {
      if (column.kind !== "relation" && !datasetReadOnly(column)) {
        rowValues[field] = Object.hasOwn(incoming, field) ? incoming[field] : datasetNormalize(column, column.default, column.required);
      }
    }
  } else {
    rowValues = { ...storedJson(existing.payload, binding), ...incoming };
  }
  const errors = materializeDatasetFormulas(programs, rowValues);
  const storedErrors = errors && datasetJson(errors, true);
  if (datasetSize(rowValues) > DATASET_MAX_ROW_BYTES) datasetFail("DATASET_ROW_TOO_LARGE", { max: DATASET_MAX_ROW_BYTES });
  const now = Date.now() / 1000;
  const rowId = existing ? String(existing.id) : crypto.randomUUID().replace(/-/g, "");
  const previousErrors = existing?.formula_errors == null ? null : datasetJson(storedJson(existing.formula_errors, binding), true);
  const valuesChanged = !existing || storedErrors !== previousErrors
    || datasetJson(rowValues, true) !== datasetJson(storedJson(existing.payload, binding), true);
  if (!existing) {
    await connection.run(
      'INSERT INTO superstep_dataset_rows (dataset_id, id, "values", formula_errors, revision, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?)',
      [datasetIdValue, rowId, datasetJson(rowValues, false), storedErrors, 1, now, now],
    );
  }
  let linksChanged = false;
  for (const [field, targetRowId] of links) {
    if (await datasetSetEdge(connection, {
      datasetId: datasetIdValue, rowId, field, targetDatasetId: datasetTargetId(columns[field]), targetRowId,
    })) linksChanged = true;
  }
  if (existing && (valuesChanged || linksChanged)) {
    await connection.run(
      'UPDATE superstep_dataset_rows SET "values" = ?, formula_errors = ?, revision = ?, updated = ? WHERE dataset_id = ? AND id = ?',
      [datasetJson(rowValues, false), storedErrors, Number(existing.revision) + 1, now, datasetIdValue, rowId],
    );
  }
  if (existing && valuesChanged) {
    await connection.run("DELETE FROM superstep_dataset_keys WHERE dataset_id = ? AND row_id = ?", [datasetIdValue, rowId]);
  }
  for (const [field, column] of Object.entries(columns)) {
    if (!valuesChanged || !column.unique || rowValues[field] === null || rowValues[field] === undefined) continue;
    try {
      await connection.run(
        "INSERT INTO superstep_dataset_keys (dataset_id, field, digest, row_id) VALUES (?, ?, ?, ?)",
        [datasetIdValue, field, datasetDigest(rowValues[field]), rowId],
      );
    } catch (error) {
      if (isUniqueViolation(error)) datasetFail("DATASET_UNIQUE_CONFLICT");
      throw error;
    }
  }
  const stored = await datasetReadRow(connection, datasetIdValue, rowId, fields, columns);
  if (!stored) datasetFail("DATASET_STORAGE_ERROR", { binding });
  // An empty field list asks for identifiers only, the shape a write-only connected token receives.
  const outcome = fields.length ? datasetRow(stored, fields, binding) : { id: String(stored.id), revision: Number(stored.revision) };
  const result = { inserted: !existing, row: outcome };
  await connection.run(
    "INSERT INTO superstep_dataset_receipts (dataset_id, operation_id, fingerprint, result, created) VALUES (?, ?, ?, ?, ?)",
    [datasetIdValue, operationId, fingerprint, datasetJson({ row_id: rowId, revision: Number(stored.revision), inserted: !existing }, true), now],
  );
  return result;
}

async function datasetDelete(connection: SqlConnection, datasetIdValue: string, columns: Record<string, DatasetColumn>, fields: string[], argumentsValue: Record<string, unknown>, operationId: string, binding: string): Promise<Record<string, unknown>> {
  if (!/^[A-Za-z0-9_.:-]{1,128}$/.test(operationId)) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  const names = Object.keys(argumentsValue).sort().join(",");
  if (names !== "row_id" && names !== "key,value") datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  let target: { key: string | null; row_id: string | null; value: unknown };
  if (names === "row_id") {
    const rowId = argumentsValue.row_id;
    if (typeof rowId !== "string" || rowId.length < 1 || rowId.length > 100) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
    target = { key: null, row_id: rowId, value: null };
  } else {
    const key = argumentsValue.key;
    if (typeof key !== "string") datasetFail("DATASET_UPSERT_KEY_INVALID", { field: String(key) });
    const column = datasetColumn(columns, key);
    const raw = argumentsValue.value;
    if (!column.unique || (raw !== null && typeof raw === "object")) datasetFail("DATASET_UPSERT_KEY_INVALID", { field: key });
    const value = datasetNormalize(column, raw, false);
    if (value === null || value === undefined) datasetFail("DATASET_UPSERT_KEY_INVALID", { field: key });
    target = { key, row_id: null, value };
  }
  const fingerprint = writeFingerprint({ arguments: target, fields, operation: "delete_row" });
  const previous = await connection.get(
    "SELECT fingerprint, result FROM superstep_dataset_receipts WHERE dataset_id = ? AND operation_id = ?",
    [datasetIdValue, operationId],
  );
  if (previous) {
    if (previous.fingerprint !== fingerprint) datasetFail("DATASET_RECEIPT_CONFLICT");
    return storedJson(previous.result, binding);
  }
  let rowId = target.row_id;
  if (target.key !== null) {
    const hit = await connection.get(
      "SELECT row_id FROM superstep_dataset_keys WHERE dataset_id = ? AND field = ? AND digest = ?",
      [datasetIdValue, target.key, datasetDigest(target.value)],
    );
    rowId = hit ? String(hit.row_id) : null;
  }
  const row = rowId === null ? undefined : await connection.get(
    "SELECT id FROM superstep_dataset_rows WHERE dataset_id = ? AND id = ?", [datasetIdValue, rowId],
  );
  // A row that is already gone fails without a receipt.
  if (!row) datasetFail("DATASET_ROW_NOT_FOUND");
  const deleted = String(row.id);
  if (await connection.hasTable("superstep_dataset_edges")) {
    const incoming = await connection.get(
      "SELECT row_id FROM superstep_dataset_edges WHERE target_dataset_id = ? AND target_row_id = ? LIMIT 1", [datasetIdValue, deleted],
    );
    if (incoming) datasetFail("DATASET_RELATION_REFERENCED");
    await connection.run("DELETE FROM superstep_dataset_edges WHERE dataset_id = ? AND row_id = ?", [datasetIdValue, deleted]);
  }
  await connection.run("DELETE FROM superstep_dataset_keys WHERE dataset_id = ? AND row_id = ?", [datasetIdValue, deleted]);
  await connection.run("DELETE FROM superstep_dataset_rows WHERE dataset_id = ? AND id = ?", [datasetIdValue, deleted]);
  const result = { deleted: true, row_id: deleted };
  await connection.run(
    "INSERT INTO superstep_dataset_receipts (dataset_id, operation_id, fingerprint, result, created) VALUES (?, ?, ?, ?, ?)",
    [datasetIdValue, operationId, fingerprint, datasetJson(result, true), Date.now() / 1000],
  );
  return result;
}

async function datasetStandalone(binding: string, operation: string, fields: string[], argumentsValue: Record<string, unknown>, operationId?: string): Promise<Record<string, unknown>> {
  const [group] = datasetStorageGroups(datasetDependencies(binding), false);
  const { ids } = group;
  const datasetIdValue = ids.get(binding)!;
  const contracts = new Map([...ids.keys()].map(name => [name, datasetLocalContract(name, ids)]));
  const columns = contracts.get(binding)!.columns;
  const programs = datasetFormulaProgram(binding, columns);
  const allowed = DATASET_OPERATION_INPUTS[operation];
  if (!allowed || !plainObject(argumentsValue) || Object.keys(argumentsValue).some((key) => !allowed.includes(key)) || (!fields.length && operation !== "insert_row" && operation !== "upsert_row") || new Set(fields).size !== fields.length) {
    datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
  }
  for (const field of fields) datasetColumn(columns, field);
  const connection = await openDataset(binding, group);
  const write = operation === "insert_row" || operation === "upsert_row" || operation === "delete_row";
  try {
    return await connection.transaction(write, async () => {
      await datasetStorageReady(connection, binding, datasetRelationTargets(binding).size > 0);
      if (write) {
        await datasetLock(connection, ids.values());
        await datasetExpireReceipts(connection, datasetIdValue);
      }
      for (const [name, id] of ids) await datasetSchemasMatch(connection, id, name, contracts.get(name));
      if (write) {
        if (operationId === undefined) datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
        if (operation === "delete_row") return datasetDelete(connection, datasetIdValue, columns, fields, argumentsValue, operationId, binding);
        return datasetWrite(connection, datasetIdValue, columns, operation, fields, argumentsValue, operationId, binding, programs);
      }
      if (operation === "aggregate_rows") return datasetAggregate(connection, datasetIdValue, columns, fields, argumentsValue, binding);
      if (operation === "find_rows") return datasetFind(connection, datasetIdValue, columns, fields, argumentsValue, binding);
      if (operation === "get_row") {
        const rowId = argumentsValue.row_id;
        if (Object.keys(argumentsValue).length !== 1 || typeof rowId !== "string" || rowId.length < 1 || rowId.length > 100) {
          datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
        }
        const row = await datasetReadRow(connection, datasetIdValue, rowId, fields, columns);
        if (!row) datasetFail("DATASET_ROW_NOT_FOUND");
        return datasetRow(row, fields, binding);
      }
      datasetFail("DATASET_NODE_ARGUMENTS_INVALID");
    });
  } catch (error) {
    if (error instanceof Error && error.message.startsWith("DATASET_")) throw error;
    datasetFail("DATASET_STORAGE_ERROR", { binding });
  } finally {
    await connection.close();
  }
}
'''
