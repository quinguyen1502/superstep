"""Python and TypeScript runtime helpers for exported workflows that access Superstep Storage."""

PY_STORAGE = r'''
STORAGE_RUN_ID = os.environ.get("SUPERSTEP_RUN_ID") or os.urandom(8).hex()
STORAGE_ALLOWED_EXTS = {".txt", ".csv", ".md", ".json"}
STORAGE_ALLOWED_MIMES = {
    "text/plain", "text/csv", "application/csv", "text/markdown",
    "text/x-markdown", "application/json", "text/json", "application/octet-stream",
}
STORAGE_DEFAULT_MIMES = {
    ".txt": "text/plain", ".csv": "text/csv",
    ".md": "text/markdown", ".json": "application/json",
}
STORAGE_MAX_WRITE_BYTES = 1024 * 1024


def storage_config(prefix: str, op: str, file_env: str = "") -> Optional[tuple]:
    """Resolve Storage collection env vars; return None in offline mock mode when unconfigured."""
    base = (os.environ.get(f"{prefix}_API_URL") or os.environ.get("SUPERSTEP_URL") or "").strip().rstrip("/")
    cid = (os.environ.get(f"{prefix}_ID") or "").strip()
    token = (os.environ.get(f"{prefix}_TOKEN") or "").strip()
    missing = [n for n, v in (("SUPERSTEP_URL", base), (f"{prefix}_ID", cid), (f"{prefix}_TOKEN", token)) if not v]
    fval = (os.environ.get(file_env) or "").strip() if file_env else ""
    if missing:
        need = missing + ([file_env] if file_env and not fval else [])
        if os.environ.get("LLM_PROVIDER"):
            raise RuntimeError(f"Storage {prefix} ({op}): set {', '.join(need)}")
        print(f"(offline mock) Storage {prefix} ({op}): {', '.join(need)} not set: mock result", file=sys.stderr)
        return None
    if file_env and not fval:
        raise RuntimeError(f"Storage {prefix} ({op}): set {file_env}")
    raw_kb = os.environ.get("STUDIO_STORAGE_READ_MAX_KB")
    try:
        max_kb = max(1, int(raw_kb)) if raw_kb is not None and str(raw_kb).strip() else 64
    except ValueError:
        max_kb = 64
    return base, cid, token, fval, max_kb * 1024


def storage_check_meta(name: str, content_type: str) -> None:
    """Validate supported text/CSV/Markdown/JSON file extensions and MIME types."""
    ext = os.path.splitext((name or "").lower())[1]
    if ext not in STORAGE_ALLOWED_EXTS:
        raise ValueError(f"Unsupported Storage file extension: {name!r}")
    mime = (content_type or "").partition(";")[0].strip().lower()
    allowed = STORAGE_ALLOWED_MIMES | ({"application/vnd.ms-excel"} if ext == ".csv" else set())
    if mime and mime not in allowed:
        raise ValueError(f"Unsupported Storage MIME type {mime!r} for {name!r}")


def storage_write_payload(filename: Any, content: Any) -> tuple:
    """Validate write basename and UTF-8 payload within 1 MiB."""
    clean = filename.strip() if isinstance(filename, str) else ""
    if (
        not clean or len(clean) > 255 or clean in (".", "..") or "/" in clean or "\\" in clean
        or any(unicodedata.category(ch) == "Cc" for ch in clean)
    ):
        raise ValueError(f"Invalid Storage filename: {filename!r}")
    ext = os.path.splitext(clean.lower())[1]
    mime = STORAGE_DEFAULT_MIMES.get(ext)
    if mime is None:
        raise ValueError(f"Unsupported Storage write extension: {clean!r}")
    if isinstance(content, (dict, list)) and mime == "application/json":
        text = json.dumps(content, ensure_ascii=False, indent=2)
    elif isinstance(content, str):
        text = content
    else:
        raise ValueError("Storage write content must be UTF-8 text (or object/array for .json)")
    if "\x00" in text:
        raise ValueError("Storage write content cannot contain NUL bytes")
    raw = text.encode("utf-8")
    if len(raw) > STORAGE_MAX_WRITE_BYTES:
        raise ValueError("Storage write content exceeds 1024 KiB limit")
    return clean, mime, raw


def storage_request_json(method: str, url: str, token: str, **kw) -> dict:
    """Call Superstep's Public v1 Storage API and unwrap the standard JSON envelope."""
    headers = {**kw.pop("headers", {}), "Authorization": f"Bearer {token}"}
    try:
        r = httpx.request(method, url, headers=headers, timeout=30, follow_redirects=False, **kw)
        body = r.json()
    except (httpx.HTTPError, ValueError) as error:
        raise RuntimeError(f"Storage API request failed ({type(error).__name__})") from None
    if r.status_code >= 400 or not (isinstance(body, dict) and body.get("success")):
        err = (body.get("error") if isinstance(body, dict) else None) or {}
        code = err.get("code") or f"HTTP {r.status_code}"
        msg = str(err.get("message") or "")[:200]
        raise RuntimeError(f"Storage API error: {code} {msg}".rstrip())
    return body.get("data") or {}


def storage_list_files(prefix: str, query: Any = "", limit: Any = 20) -> dict:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("Storage list_files limit must be an integer")
    bounded = max(1, min(50, limit))
    q = str(query or "").strip()
    cfg = storage_config(prefix, "list_files")
    if cfg is None:
        return {"collection_id": prefix, "items": []}
    base, cid, token, _, _ = cfg
    url = f"{base}/api/v1/storage/collections/{quote(cid, safe='')}/files"
    page = storage_request_json("GET", url, token, params={"q": q, "limit": bounded, "offset": 0})
    return {"collection_id": cid, "items": page.get("items") or []}


def storage_read_file(prefix: str, file_env: str = "", file_id: Any = None) -> dict:
    cfg = storage_config(prefix, "read_file", file_env)
    if cfg is None:
        fid = file_id.strip() if isinstance(file_id, str) and file_id.strip() else "offline_mock"
        return {"file_id": fid, "collection_id": prefix, "name": "mock.txt", "content_type": "text/plain", "size": 0, "text": ""}
    base, cid, token, env_fid, max_bytes = cfg
    fid = env_fid or (file_id.strip() if isinstance(file_id, str) else "")
    if not fid or len(fid) > 128 or any(ch.isspace() for ch in fid) or "/" in fid or "\\" in fid:
        raise ValueError(f"Storage {prefix}: invalid or missing file_id")
    item_url = f"{base}/api/v1/storage/collections/{quote(cid, safe='')}/files/{quote(fid, safe='')}"
    meta = storage_request_json("GET", item_url, token)
    name = str(meta.get("name") or "")
    ctype = str(meta.get("content_type") or "application/octet-stream")
    storage_check_meta(name, ctype)
    size = meta.get("size")
    if isinstance(size, int) and size > max_bytes:
        raise ValueError(f"Storage file {name!r} exceeds read limit ({max(1, max_bytes // 1024)} KiB)")
    try:
        r = httpx.get(f"{item_url}/download", headers={"Authorization": f"Bearer {token}"}, timeout=30, follow_redirects=False)
    except httpx.HTTPError as error:
        raise RuntimeError(f"Storage download failed ({type(error).__name__})") from None
    if r.status_code >= 400:
        try:
            err = (r.json().get("error") if isinstance(r.json(), dict) else None) or {}
        except ValueError:
            err = {}
        code = err.get("code") or f"HTTP {r.status_code}"
        msg = str(err.get("message") or "")[:200]
        raise RuntimeError(f"Storage API error: {code} {msg}".rstrip())
    raw = r.content
    if len(raw) > max_bytes:
        raise ValueError(f"Storage file {name!r} exceeds read limit ({max(1, max_bytes // 1024)} KiB)")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"Storage file {name!r} is not valid UTF-8 text") from None
    if "\x00" in text:
        raise ValueError(f"Storage file {name!r} contains NUL bytes")
    return {"file_id": meta.get("id") or fid, "collection_id": cid, "name": name, "content_type": ctype,
            "size": size if isinstance(size, int) else len(raw), "text": text}


def storage_write_file(prefix: str, filename: Any, content: Any, key_seed: str = "") -> dict:
    has_name = isinstance(filename, str) and bool(filename.strip())
    prepared = storage_write_payload(filename, content) if has_name else None
    cfg = storage_config(prefix, "write_file")
    if cfg is None:
        clean_name, mime, raw = prepared if prepared is not None else ("mock.txt", "text/plain", b"")
        return {"file_id": "offline_mock", "collection_id": prefix, "name": clean_name, "content_type": mime,
                "size": len(raw), "dry_run": True}
    clean_name, mime, raw = prepared if prepared is not None else storage_write_payload(filename, content)
    base, cid, token, _, _ = cfg
    content_hash = hashlib.sha256(raw).hexdigest()
    idem = "wf_" + hashlib.sha256(json.dumps([STORAGE_RUN_ID, key_seed, clean_name, content_hash]).encode()).hexdigest()[:40]
    url = f"{base}/api/v1/storage/collections/{quote(cid, safe='')}/files"
    headers = {"Content-Type": mime, "X-File-Name": quote(clean_name, safe=""), "Idempotency-Key": idem}
    item = storage_request_json("POST", url, token, headers=headers, content=raw)
    return {"file_id": item.get("id"), "collection_id": cid, "name": item.get("name"),
            "content_type": item.get("content_type"), "size": item.get("size"), "created": item.get("created")}


def storage_call(prefix: str, operation: str, args: dict, *, file_env: str = "", node_key: str = "") -> dict:
    if operation == "list_files":
        return storage_list_files(prefix, args.get("query", ""), args.get("limit", 20))
    if operation == "read_file":
        return storage_read_file(prefix, file_env=file_env, file_id=args.get("file_id"))
    if operation == "write_file":
        return storage_write_file(prefix, args.get("filename"), args.get("content"), key_seed=node_key)
    raise ValueError(f"Unsupported Storage operation: {operation!r}")


def storage_read_attachment(prefix: str, source: str, state: dict, ref: str) -> Optional[dict]:
    file_env = ref if source == "file" else ""
    cfg = storage_config(prefix, "read_file", file_env)
    if cfg is None:
        return None
    raw_fid = None if source == "file" else (state.get(ref) if isinstance(state, dict) and ref else None)
    item = storage_read_file(prefix, file_env=file_env, file_id=raw_fid)
    return {"name": item["name"], "type": item["content_type"], "text": item["text"]}


def storage_agent(prefix: str, allowed_ops: list, args: Any, key_seed: str = "") -> dict:
    if not isinstance(args, dict):
        raise ValueError("Storage tool arguments must be a JSON object")
    op = args.get("operation")
    if not isinstance(op, str) or op not in allowed_ops:
        raise PermissionError(f"Storage operation {op!r} is not allowed (expected one of {', '.join(allowed_ops)})")
    if op == "list_files":
        return storage_list_files(prefix, args.get("query", ""), args.get("limit", 20))
    if op == "read_file":
        return storage_read_file(prefix, file_id=args.get("file_id"))
    return storage_write_file(prefix, args.get("filename"), args.get("content"), key_seed=key_seed)
'''

TS_STORAGE = r'''
const STORAGE_RUN_ID = env("SUPERSTEP_RUN_ID") || crypto.randomUUID();
const STORAGE_ALLOWED_EXTS = new Set([".txt", ".csv", ".md", ".json"]);
const STORAGE_ALLOWED_MIMES = new Set([
  "text/plain", "text/csv", "application/csv", "text/markdown",
  "text/x-markdown", "application/json", "text/json", "application/octet-stream",
]);
const STORAGE_DEFAULT_MIMES: Record<string, string> = {
  ".txt": "text/plain", ".csv": "text/csv", ".md": "text/markdown", ".json": "application/json",
};
const STORAGE_MAX_WRITE_BYTES = 1024 * 1024;

type StorageConfig = { base: string; cid: string; token: string; fileId: string; maxBytes: number };

/** Resolve Storage collection env vars; return null in offline mock mode when unconfigured. */
function storageConfig(prefix: string, op: string, fileEnv = ""): StorageConfig | null {
  const base = (env(`${prefix}_API_URL`) || env("SUPERSTEP_URL") || "").trim().replace(/\/+$/, "");
  const cid = (env(`${prefix}_ID`) || "").trim();
  const token = (env(`${prefix}_TOKEN`) || "").trim();
  const missing = ([["SUPERSTEP_URL", base], [`${prefix}_ID`, cid], [`${prefix}_TOKEN`, token]] as const)
    .filter(([, v]) => !v).map(([k]) => k);
  const fval = fileEnv ? (env(fileEnv) || "").trim() : "";
  if (missing.length) {
    const need = fileEnv && !fval ? [...missing, fileEnv] : missing;
    if (env("LLM_PROVIDER")) throw new Error(`Storage ${prefix} (${op}): set ${need.join(", ")}`);
    console.error(`(offline mock) Storage ${prefix} (${op}): ${need.join(", ")} not set: mock result`);
    return null;
  }
  if (fileEnv && !fval) throw new Error(`Storage ${prefix} (${op}): set ${fileEnv}`);
  const rawKb = env("STUDIO_STORAGE_READ_MAX_KB");
  const parsedKb = rawKb && rawKb.trim() ? Number(rawKb.trim()) : 64;
  const maxKb = Number.isFinite(parsedKb) && parsedKb >= 1 ? Math.trunc(parsedKb) : 64;
  return { base, cid, token, fileId: fval, maxBytes: maxKb * 1024 };
}

function storageExt(name: string): string {
  const dot = name.toLowerCase().lastIndexOf(".");
  return dot >= 0 ? name.toLowerCase().slice(dot) : "";
}

/** Validate supported text/CSV/Markdown/JSON file extensions and MIME types. */
function storageCheckMeta(name: string, contentType: string): void {
  const ext = storageExt(name);
  if (!STORAGE_ALLOWED_EXTS.has(ext)) throw new Error(`Unsupported Storage file extension: ${JSON.stringify(name)}`);
  const mime = (contentType || "").split(";", 1)[0].trim().toLowerCase();
  if (mime && !STORAGE_ALLOWED_MIMES.has(mime) && !(ext === ".csv" && mime === "application/vnd.ms-excel")) {
    throw new Error(`Unsupported Storage MIME type ${JSON.stringify(mime)} for ${JSON.stringify(name)}`);
  }
}

/** Validate write basename and UTF-8 payload within 1 MiB. */
function storageWritePayload(filename: unknown, content: unknown): { name: string; mime: string; raw: Uint8Array } {
  const clean = typeof filename === "string" ? filename.trim() : "";
  if (
    !clean || clean.length > 255 || clean === "." || clean === ".." || clean.includes("/") || clean.includes("\\")
    || /[\u0000-\u001f\u007f-\u009f]/.test(clean)
  ) {
    throw new Error(`Invalid Storage filename: ${JSON.stringify(filename)}`);
  }
  const mime = STORAGE_DEFAULT_MIMES[storageExt(clean)];
  if (!mime) throw new Error(`Unsupported Storage write extension: ${JSON.stringify(clean)}`);
  let text: string;
  if (mime === "application/json" && content !== null && typeof content === "object") {
    text = JSON.stringify(content, null, 2);
  } else if (typeof content === "string") {
    text = content;
  } else {
    throw new Error("Storage write content must be UTF-8 text (or object/array for .json)");
  }
  if (text.includes("\u0000")) throw new Error("Storage write content cannot contain NUL bytes");
  const raw = new TextEncoder().encode(text);
  if (raw.byteLength > STORAGE_MAX_WRITE_BYTES) throw new Error("Storage write content exceeds 1024 KiB limit");
  return { name: clean, mime, raw };
}

/** Call Superstep's Public v1 Storage API and unwrap the standard JSON envelope. */
async function storageRequestJson(method: string, url: string, token: string, init: RequestInit = {}): Promise<Record<string, unknown>> {
  let r: Response;
  let body: { success?: boolean; data?: unknown; error?: { code?: unknown; message?: unknown } | null };
  try {
    const headers = { ...(init.headers as Record<string, string> | undefined), Authorization: `Bearer ${token}` };
    r = await fetch(url, { ...init, method, headers, redirect: "manual", signal: AbortSignal.timeout(30_000) });
    body = (await r.json()) as typeof body;
  } catch (error) {
    throw new Error(`Storage API request failed (${String((error as { name?: unknown })?.name ?? "Error")})`);
  }
  if (r.status >= 400 || !body?.success) {
    const err = body?.error ?? {};
    const code = String(err.code ?? `HTTP ${r.status}`);
    const msg = String(err.message ?? "").slice(0, 200);
    throw new Error(`Storage API error: ${code}${msg ? ` ${msg}` : ""}`);
  }
  return (body.data && typeof body.data === "object" ? body.data : {}) as Record<string, unknown>;
}

async function storageListFiles(prefix: string, query: unknown = "", limit: unknown = 20): Promise<Record<string, unknown>> {
  if (typeof limit !== "number" || !Number.isInteger(limit)) throw new Error("Storage list_files limit must be an integer");
  const bounded = Math.max(1, Math.min(50, limit));
  const q = String(query ?? "").trim();
  const cfg = storageConfig(prefix, "list_files");
  if (!cfg) return { collection_id: prefix, items: [] };
  const qs = new URLSearchParams({ q, limit: String(bounded), offset: "0" }).toString();
  const url = `${cfg.base}/api/v1/storage/collections/${encodeURIComponent(cfg.cid)}/files?${qs}`;
  const page = await storageRequestJson("GET", url, cfg.token);
  return { collection_id: cfg.cid, items: Array.isArray(page.items) ? page.items : [] };
}

async function storageReadFile(prefix: string, fileEnv = "", fileId: unknown = null): Promise<Record<string, unknown>> {
  const cfg = storageConfig(prefix, "read_file", fileEnv);
  if (!cfg) {
    const fid = typeof fileId === "string" && fileId.trim() ? fileId.trim() : "offline_mock";
    return { file_id: fid, collection_id: prefix, name: "mock.txt", content_type: "text/plain", size: 0, text: "" };
  }
  const fid = cfg.fileId || (typeof fileId === "string" ? fileId.trim() : "");
  if (!fid || fid.length > 128 || /\s/.test(fid) || fid.includes("/") || fid.includes("\\")) {
    throw new Error(`Storage ${prefix}: invalid or missing file_id`);
  }
  const itemUrl = `${cfg.base}/api/v1/storage/collections/${encodeURIComponent(cfg.cid)}/files/${encodeURIComponent(fid)}`;
  const meta = await storageRequestJson("GET", itemUrl, cfg.token);
  const name = String(meta.name ?? "");
  const ctype = String(meta.content_type ?? "application/octet-stream");
  storageCheckMeta(name, ctype);
  const size = typeof meta.size === "number" ? meta.size : null;
  if (size !== null && size > cfg.maxBytes) {
    throw new Error(`Storage file ${JSON.stringify(name)} exceeds read limit (${Math.max(1, Math.floor(cfg.maxBytes / 1024))} KiB)`);
  }
  let dl: Response;
  try {
    dl = await fetch(`${itemUrl}/download`, { headers: { Authorization: `Bearer ${cfg.token}` }, redirect: "manual", signal: AbortSignal.timeout(30_000) });
  } catch (error) {
    throw new Error(`Storage download failed (${String((error as { name?: unknown })?.name ?? "Error")})`);
  }
  if (dl.status >= 400) {
    const errBody = await dl.json().catch(() => null) as { error?: { code?: unknown; message?: unknown } } | null;
    const code = String(errBody?.error?.code ?? `HTTP ${dl.status}`);
    const msg = String(errBody?.error?.message ?? "").slice(0, 200);
    throw new Error(`Storage API error: ${code}${msg ? ` ${msg}` : ""}`);
  }
  const raw = new Uint8Array(await dl.arrayBuffer());
  if (raw.byteLength > cfg.maxBytes) {
    throw new Error(`Storage file ${JSON.stringify(name)} exceeds read limit (${Math.max(1, Math.floor(cfg.maxBytes / 1024))} KiB)`);
  }
  let text: string;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(raw);
  } catch {
    throw new Error(`Storage file ${JSON.stringify(name)} is not valid UTF-8 text`);
  }
  if (text.includes("\u0000")) throw new Error(`Storage file ${JSON.stringify(name)} contains NUL bytes`);
  return { file_id: meta.id ?? fid, collection_id: cfg.cid, name, content_type: ctype, size: size ?? raw.byteLength, text };
}

async function storageWriteFile(prefix: string, filename: unknown, content: unknown, keySeed = ""): Promise<Record<string, unknown>> {
  const hasName = typeof filename === "string" && Boolean(filename.trim());
  const prepared = hasName ? storageWritePayload(filename, content) : null;
  const cfg = storageConfig(prefix, "write_file");
  if (!cfg) {
    const out = prepared ?? { name: "mock.txt", mime: "text/plain", raw: new Uint8Array(0) };
    return { file_id: "offline_mock", collection_id: prefix, name: out.name, content_type: out.mime, size: out.raw.byteLength, dry_run: true };
  }
  const { name: cleanName, mime, raw } = prepared ?? storageWritePayload(filename, content);
  const contentHashBytes = new Uint8Array(await crypto.subtle.digest("SHA-256", raw as unknown as BufferSource));
  const contentHash = [...contentHashBytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  const idemPayload = new TextEncoder().encode(JSON.stringify([STORAGE_RUN_ID, keySeed, cleanName, contentHash]));
  const idemBytes = new Uint8Array(await crypto.subtle.digest("SHA-256", idemPayload));
  const idem = "wf_" + [...idemBytes].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 40);
  const url = `${cfg.base}/api/v1/storage/collections/${encodeURIComponent(cfg.cid)}/files`;
  const item = await storageRequestJson("POST", url, cfg.token, {
    headers: { "Content-Type": mime, "X-File-Name": encodeURIComponent(cleanName), "Idempotency-Key": idem },
    body: raw as unknown as BodyInit,
  });
  return { file_id: item.id, collection_id: cfg.cid, name: item.name, content_type: item.content_type, size: item.size, created: item.created };
}

async function storageCall(prefix: string, operation: string, args: Record<string, unknown>, fileEnv = "", nodeKey = ""): Promise<Record<string, unknown>> {
  if (operation === "list_files") return await storageListFiles(prefix, args.query ?? "", args.limit ?? 20);
  if (operation === "read_file") return await storageReadFile(prefix, fileEnv, args.file_id);
  if (operation === "write_file") return await storageWriteFile(prefix, args.filename, args.content, nodeKey);
  throw new Error(`Unsupported Storage operation: ${JSON.stringify(operation)}`);
}

async function storageReadAttachment(prefix: string, source: string, state: object, ref: string): Promise<{ name: string; type: string; text: string } | null> {
  const fileEnv = source === "file" ? ref : "";
  const cfg = storageConfig(prefix, "read_file", fileEnv);
  if (!cfg) return null;
  const rawFid = source === "file" ? null : (ref ? (state as Record<string, unknown>)[ref] : null);
  const item = await storageReadFile(prefix, fileEnv, rawFid);
  return { name: String(item.name ?? ""), type: String(item.content_type ?? ""), text: String(item.text ?? "") };
}

async function storageAgent(prefix: string, allowedOps: string[], args: unknown, keySeed = ""): Promise<Record<string, unknown>> {
  if (args === null || typeof args !== "object" || Array.isArray(args)) {
    throw new Error("Storage tool arguments must be a JSON object");
  }
  const obj = args as Record<string, unknown>;
  const op = obj.operation;
  if (typeof op !== "string" || !allowedOps.includes(op)) {
    throw new Error(`Storage operation ${JSON.stringify(op)} is not allowed (expected one of ${allowedOps.join(", ")})`);
  }
  if (op === "list_files") return await storageListFiles(prefix, obj.query ?? "", obj.limit ?? 20);
  if (op === "read_file") return await storageReadFile(prefix, "", obj.file_id);
  return await storageWriteFile(prefix, obj.filename, obj.content, keySeed);
}
'''
