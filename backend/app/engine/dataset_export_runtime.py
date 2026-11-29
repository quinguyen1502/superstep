"""Connected Dataset adapters embedded in the generated projects."""

PY_DATASET = r'''
# --- Dataset bindings -------------------------------------------------------------------------------------------
def dataset_operation_id(config: RunnableConfig) -> str:
    namespace = (config.get("metadata") or {}).get("langgraph_checkpoint_ns")
    return hashlib.sha256(namespace.encode()).hexdigest() if isinstance(namespace, str) and namespace else uuid.uuid4().hex


def dataset_connected_binding(binding: str, *, require_token: bool):
    address, token, dataset_id = (os.getenv(f"{binding}_{suffix}") for suffix in ("API_URL", "API_TOKEN", "ID"))
    if not address or not dataset_id or (require_token and not token):
        token_setting = f", {binding}_API_TOKEN" if require_token else ""
        raise RuntimeError(f"DATASET_BINDING_MISSING: set {binding}_API_URL{token_setting} and {binding}_ID")
    try:
        base = httpx.URL(address)
    except (httpx.InvalidURL, ValueError):
        raise RuntimeError(f"DATASET_BINDING_INVALID: invalid {binding}_API_URL") from None
    if (base.scheme not in ("http", "https") or not base.host or base.userinfo or base.query or base.fragment
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", dataset_id)):
        raise RuntimeError(f"DATASET_BINDING_INVALID: check {binding}_API_URL and {binding}_ID")
    return str(base).rstrip("/"), token, dataset_id


def dataset_connected_contract(binding: str, *, writes=(), require_token: bool = False):
    base, token, dataset_id = dataset_connected_binding(binding, require_token=require_token)
    columns, credentials = [], {}
    for column in DATASET_BINDINGS[binding]["columns"]:
        relation = column.get("relation")
        if relation is not None:
            target = relation["target_binding"]
            if target not in DATASET_BINDINGS or dataset_backend(target) != "superstep":
                raise AppError("DATASET_BINDING_INVALID", setting=target)
            target_base, target_token, target_id = dataset_connected_binding(target, require_token=column["key"] in writes)
            if target_base != base or target_id == dataset_id:
                raise AppError("DATASET_BINDING_INVALID", setting=target)
            column = {**column, "relation": {"target_dataset_id": target_id, "display_key": relation["display_key"]}}
            if column["key"] in writes:
                credentials[target_id] = {"dataset_id": target_id, "token": target_token}
        columns.append(column)
    return base, token, dataset_id, columns, list(credentials.values())


def dataset_call(binding: str, operation: str, fields: list[str], arguments: dict, operation_id: str | None = None) -> dict:
    if binding not in DATASET_BINDINGS:
        raise RuntimeError("DATASET_BINDING_MISSING: configure the Dataset in Studio before exporting")
    backend = dataset_backend(binding)
    if backend != "superstep":
        return dataset_standalone(binding, backend, operation, fields, arguments, operation_id)
    writes = (arguments.get("values") or {}) if operation in {"insert_row", "upsert_row"} else ()
    base, token, dataset_id, columns, credentials = dataset_connected_contract(binding, writes=writes, require_token=True)
    url = base + "/api/datasets/" + dataset_id + "/connected"
    request = {"version": 1, "operation": operation, "columns": columns, "fields": fields, "arguments": arguments}
    if operation_id is not None:
        request["operation_id"] = operation_id
    if credentials:
        request["relation_credentials"] = credentials
    with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
        for attempt in range(2):
            try:
                with client.stream("POST", url, json=request, headers={"Authorization": f"Bearer {token}"}) as response:
                    if response.status_code in (502, 503, 504) and attempt == 0:
                        continue
                    if response.is_redirect:
                        raise RuntimeError("DATASET_TRANSPORT_ERROR: the server returned a redirect")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        if len(body) + len(chunk) > 2_097_152:
                            raise RuntimeError("DATASET_TRANSPORT_ERROR: response exceeded 2 MiB")
                        body.extend(chunk)
                    try:
                        payload = json.loads(body)
                    except ValueError:
                        raise RuntimeError(f"DATASET_TRANSPORT_ERROR: HTTP {response.status_code}") from None
                    if response.is_success and isinstance(payload, dict) and payload.get("success") is True and isinstance(payload.get("data"), dict):
                        return payload["data"]
                    error = (payload.get("error") or {}) if isinstance(payload, dict) else {}
                    code = error.get("code") if isinstance(error, dict) else None
                    if isinstance(code, str) and re.fullmatch(r"[A-Z0-9_]{1,80}", code):
                        raise RuntimeError(f"{code}: the connected Dataset rejected {operation}")
                    raise RuntimeError(f"DATASET_TRANSPORT_ERROR: HTTP {response.status_code}")
            except (httpx.TransportError, httpx.DecodingError):
                if attempt:
                    raise RuntimeError("DATASET_TRANSPORT_ERROR: could not reach the connected Dataset") from None
    raise RuntimeError("DATASET_TRANSPORT_ERROR: could not reach the connected Dataset")


def dataset_agent(binding: str, fields: list[str], allowed: dict, limit: int, args: dict,
                  writes: dict | None = None, operation_id: str | None = None) -> dict:
    """One Agent tool call: Find rows, or Insert row / Upsert row limited to the tool's write fields."""
    operations = (writes or {}).get("operations") or ["find_rows"]
    explicit = any(operation != "find_rows" for operation in operations)
    if not isinstance(args, dict) or (not explicit and "operation" in args):
        raise ValueError("DATASET_NODE_ARGUMENTS_INVALID")
    operation = args.get("operation", "find_rows")
    if operation not in operations:
        raise ValueError("DATASET_NODE_ARGUMENTS_INVALID")
    if operation in ("insert_row", "upsert_row"):
        values = args.get("values")
        if (args.keys() - {"operation", "values"} or not isinstance(values, dict) or not values
                or any(field not in writes["write_fields"] for field in values)
                or any(isinstance(value, dict) or (isinstance(value, list) and not all(isinstance(item, str) for item in value))
                       for value in values.values())):
            raise ValueError("DATASET_NODE_ARGUMENTS_INVALID")
        arguments = {"values": values}
        if operation == "upsert_row":
            if values.get(writes["key"]) is None:
                raise ValueError("DATASET_UPSERT_KEY_INVALID")
            arguments["key"] = writes["key"]
        # As in Studio, the model sees row values only through a tool that can also Find rows.
        readable = "find_rows" in operations
        result = dataset_call(binding, operation, fields if readable else [], arguments, operation_id or uuid.uuid4().hex)
        row = result["row"]
        outcome = {"row_id": row["id"], "inserted": result["inserted"]}
        if readable and "values" in row:
            outcome["values"] = row["values"]
        return outcome
    allowed_inputs = {"filters", "filter_tree", "operation"}
    if operation == "aggregate_rows":
        allowed_inputs.update({"summaries", "group_by"})
    if args.keys() - allowed_inputs or {"filters", "filter_tree"} <= args.keys():
        raise ValueError("DATASET_NODE_ARGUMENTS_INVALID")
    filters = args.get("filters", [])
    if not isinstance(filters, list) or len(filters) > 12:
        raise ValueError("DATASET_NODE_ARGUMENTS_INVALID")
    for _, rule in filter_rules(args):
        if (not isinstance(rule, dict) or not isinstance(rule.get("field"), str)
                or rule.get("op") not in allowed.get(rule["field"], [])):
            raise ValueError("DATASET_FILTER_INVALID")
    request = {"filters": filters} if args.get("filter_tree") is None else {"filter_tree": args["filter_tree"]}
    if operation == "aggregate_rows":
        summaries, grouping = args.get("summaries"), args.get("group_by")
        if not isinstance(summaries, dict) or not summaries or set(summaries) - set(fields) or (grouping is not None and grouping not in fields):
            raise ValueError("DATASET_NODE_ARGUMENTS_INVALID")
        page = dataset_call(binding, operation, fields, {**request, "summaries": summaries, "group_by": grouping})
        groups = []
        length = len(json.dumps({**page, "groups": []}, ensure_ascii=False)) + 5
        for group in page["groups"]:
            length += len(json.dumps(group, ensure_ascii=False)) + 2
            if length > 8000:
                break
            groups.append(group)
        return {**page, "groups": groups, "truncated": page["truncated"] or len(groups) < len(page["groups"])}
    page = dataset_call(binding, "find_rows", fields, {**request, "limit": limit})
    rows, length = [], 0
    for item in page["items"]:
        length += len(json.dumps(item["values"], ensure_ascii=False)) + 2
        if length > 7950:
            break
        rows.append(item["values"])
    return {"rows": rows, "truncated": len(rows) < len(page["items"]) or page["next_offset"] is not None}
'''

TS_DATASET = r'''
// --- Dataset bindings ---------------------------------------------------------------------------------------
async function datasetOperationId(config: unknown): Promise<string> {
  const runtime = config as { executionInfo?: { taskId?: string }; metadata?: Record<string, unknown> } | undefined;
  const namespace = runtime?.executionInfo?.taskId ?? runtime?.metadata?.langgraph_checkpoint_ns;
  if (typeof namespace !== "string" || !namespace) return crypto.randomUUID();
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(namespace));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function datasetConnectedBinding(binding: string, requireToken: boolean) {
  const address = env(binding + "_API_URL"), token = env(binding + "_API_TOKEN"), id = env(binding + "_ID");
  if (!address || !id || (requireToken && !token)) {
    const tokenSetting = requireToken ? `, ${binding}_API_TOKEN` : "";
    throw new Error(`DATASET_BINDING_MISSING: set ${binding}_API_URL${tokenSetting} and ${binding}_ID`);
  }
  let base: URL;
  try { base = new URL(address); }
  catch { throw new Error(`DATASET_BINDING_INVALID: invalid ${binding}_API_URL`); }
  if (!["http:", "https:"].includes(base.protocol) || base.username || base.password || base.search || base.hash || !/^[A-Za-z0-9_-]{1,100}$/.test(id)) {
    throw new Error(`DATASET_BINDING_INVALID: check ${binding}_API_URL and ${binding}_ID`);
  }
  return { baseUrl: base.href.replace(/\/+$/, ""), token, id };
}

function datasetConnectedContract(binding: string, writes: Record<string, unknown>, requireToken: boolean) {
  const source = datasetConnectedBinding(binding, requireToken);
  const credentials = new Map<string, { dataset_id: string; token: string }>();
  const columns = datasetColumns(binding).map(column => {
    const relation = column.relation;
    if (!relation) return column;
    const target = relation.target_binding;
    if (!target || !DATASET_BINDINGS[target] || datasetBackend(target) !== "superstep") {
      datasetFail("DATASET_BINDING_INVALID", { setting: target ?? column.key });
    }
    const writesRelation = Object.hasOwn(writes, column.key);
    const destination = datasetConnectedBinding(target, writesRelation);
    if (destination.baseUrl !== source.baseUrl || destination.id === source.id) {
      datasetFail("DATASET_BINDING_INVALID", { setting: target });
    }
    if (writesRelation && destination.token) {
      credentials.set(destination.id, { dataset_id: destination.id, token: destination.token });
    }
    return { ...column, relation: { target_dataset_id: destination.id, display_key: relation.display_key } };
  });
  return { ...source, columns, credentials: [...credentials.values()] };
}

export async function datasetCall(binding: string, operation: string, fields: string[], args: Record<string, unknown>, operationId?: string) {
  if (!DATASET_BINDINGS[binding]) throw new Error("DATASET_BINDING_MISSING: configure the Dataset in Studio before exporting");
  const backend = datasetBackend(binding);
  if (backend !== "superstep") return await datasetStandalone(binding, operation, fields, args, operationId);
  const writes = (operation === "insert_row" || operation === "upsert_row") && plainObject(args.values) ? args.values : {};
  const { baseUrl, id, token, columns, credentials } = datasetConnectedContract(binding, writes, true);
  const url = baseUrl + "/api/datasets/" + id + "/connected";
  const body = JSON.stringify({ version: 1, operation, columns, fields, arguments: args,
    ...(operationId === undefined ? {} : { operation_id: operationId }),
    ...(credentials.length ? { relation_credentials: credentials } : {}) });
  const headers = { "Content-Type": "application/json", Authorization: `Bearer ${token}` };
  for (let attempt = 0; attempt < 2; attempt++) {
    let response: Response;
    let text = "";
    try {
      response = await fetch(url, { method: "POST", headers, body, redirect: "manual", signal: AbortSignal.timeout(15000) });
      if (attempt === 0 && [502, 503, 504].includes(response.status)) {
        await response.body?.cancel();
        continue;
      }
      const reader = response.body?.getReader();
      if (reader) {
        const decoder = new TextDecoder();
        let bytes = 0;
        while (true) {
          const chunk = await reader.read();
          if (chunk.done) break;
          bytes += chunk.value.byteLength;
          if (bytes > 2_097_152) {
            await reader.cancel();
            throw new RangeError("DATASET_TRANSPORT_ERROR: response exceeded 2 MiB");
          }
          text += decoder.decode(chunk.value, { stream: true });
        }
        text += decoder.decode();
      }
    } catch (error) {
      if (error instanceof RangeError) throw error;
      if (attempt === 0) continue;
      throw new Error("DATASET_TRANSPORT_ERROR: could not reach the connected Dataset");
    }
    if (response.type === "opaqueredirect" || (response.status >= 300 && response.status < 400)) {
      throw new Error("DATASET_TRANSPORT_ERROR: the server returned a redirect");
    }
    let payload: { success?: boolean; data?: Record<string, unknown>; error?: { code?: string } } | null = null;
    try { payload = JSON.parse(text); } catch { /* generic HTTP error below */ }
    if (response.ok && payload?.success === true && payload.data && typeof payload.data === "object") return payload.data;
    const code = payload?.error?.code;
    if (typeof code === "string" && /^[A-Z0-9_]{1,80}$/.test(code)) throw new Error(`${code}: the connected Dataset rejected ${operation}`);
    throw new Error(`DATASET_TRANSPORT_ERROR: HTTP ${response.status}`);
  }
  throw new Error("DATASET_TRANSPORT_ERROR: could not reach the connected Dataset");
}

type DatasetAgentWrites = { operations: string[]; write_fields?: string[]; key?: string };

// One Agent tool call: Find rows, or Insert row / Upsert row limited to the tool's write fields.
export async function datasetAgent(binding: string, fields: string[], allowed: Record<string, string[]>, limit: number, args: Record<string, unknown>,
  writes?: DatasetAgentWrites, operationId?: string) {
  const operations = writes?.operations ?? ["find_rows"];
  const explicit = operations.some(operation => operation !== "find_rows");
  if (!args || typeof args !== "object" || Array.isArray(args) || (!explicit && Object.hasOwn(args, "operation"))) {
    throw new Error("DATASET_NODE_ARGUMENTS_INVALID");
  }
  const operation = Object.hasOwn(args, "operation") ? args.operation : "find_rows";
  if (typeof operation !== "string" || !operations.includes(operation)) throw new Error("DATASET_NODE_ARGUMENTS_INVALID");
  if (operation === "insert_row" || operation === "upsert_row") {
    const values = args.values as Record<string, unknown> | undefined;
    if (Object.keys(args).some((key) => key !== "operation" && key !== "values") || !values || typeof values !== "object"
      || Array.isArray(values) || !Object.keys(values).length
      || Object.keys(values).some((field) => !(writes?.write_fields ?? []).includes(field))
      || Object.values(values).some(value => Array.isArray(value) ? value.some(item => typeof item !== "string") : value !== null && typeof value === "object")) {
      throw new Error("DATASET_NODE_ARGUMENTS_INVALID");
    }
    const request: Record<string, unknown> = { values };
    if (operation === "upsert_row") {
      const key = writes?.key ?? "";
      if (values[key] === null || values[key] === undefined) throw new Error("DATASET_UPSERT_KEY_INVALID");
      request.key = key;
    }
    // As in Studio, the model sees row values only through a tool that can also Find rows.
    const readable = operations.includes("find_rows");
    const result = await datasetCall(binding, operation, readable ? fields : [], request, operationId ?? crypto.randomUUID().replace(/-/g, ""));
    const row = result.row as { id: string; values?: Record<string, unknown> };
    return readable && row.values ? { row_id: row.id, inserted: result.inserted, values: row.values } : { row_id: row.id, inserted: result.inserted };
  }
  const names = ["filters", "filter_tree", "operation", ...(operation === "aggregate_rows" ? ["summaries", "group_by"] : [])];
  if (Object.keys(args).some(key => !names.includes(key)) || ("filters" in args && "filter_tree" in args)) throw new Error("DATASET_NODE_ARGUMENTS_INVALID");
  const filters = args.filters ?? [];
  if (!Array.isArray(filters) || filters.length > 12) throw new Error("DATASET_NODE_ARGUMENTS_INVALID");
  let rules = 0;
  const check = (rule: unknown, depth: number): void => {
    if (!plainObject(rule)) throw new Error("DATASET_FILTER_INVALID");
    if (rule.type === "group") {
      if (depth > 3 || !Array.isArray(rule.children) || !rule.children.length || rule.children.length > 20) {
        throw new Error("DATASET_FILTER_INVALID");
      }
      for (const item of rule.children) check(item, depth + 1);
      return;
    }
    if (++rules > 20 || typeof rule.field !== "string" || typeof rule.op !== "string"
        || !Object.hasOwn(allowed, rule.field) || !allowed[rule.field].includes(rule.op)) throw new Error("DATASET_FILTER_INVALID");
  };
  const selector = args.filter_tree === undefined ? { filters } : { filter_tree: args.filter_tree };
  if (args.filter_tree === undefined) for (const rule of filters) check(rule, 1);
  else check(args.filter_tree, 1);
  if (operation === "aggregate_rows") {
    if (!plainObject(args.summaries) || !Object.keys(args.summaries).length
        || Object.keys(args.summaries).some(field => !fields.includes(field))
        || (args.group_by != null && (typeof args.group_by !== "string" || !fields.includes(args.group_by)))) {
      throw new Error("DATASET_NODE_ARGUMENTS_INVALID");
    }
    const page = await datasetCall(binding, operation, fields, { ...selector, summaries: args.summaries, group_by: args.group_by });
    const output: unknown[] = [];
    const groups = page.groups as unknown[];
    let length = JSON.stringify({ ...page, groups: [] }).length + 5;
    for (const group of groups) {
      length += JSON.stringify(group).length + 2;
      if (length > 8000) break;
      output.push(group);
    }
    return { ...page, groups: output, truncated: page.truncated || output.length < groups.length };
  }
  const page = await datasetCall(binding, "find_rows", fields, { ...selector, limit });
  const items = page.items as { values: Record<string, unknown> }[];
  const rows = [];
  let length = 0;
  for (const item of items) {
    length += JSON.stringify(item.values).length + 2;
    if (length > 7950) break;
    rows.push(item.values);
  }
  return { rows, truncated: rows.length < items.length || page.next_offset !== null };
}
'''
