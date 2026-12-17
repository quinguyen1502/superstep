"""TypeScript export template strings, reserved identifiers, and literal helpers."""
from __future__ import annotations
import json, re
from typing import Any, List, Tuple
from .export_common import one_line
from .llm import CLASSIFY
from .templating import VAR_RE, _ONE_FILTER

LANGGRAPH = "npm:@langchain/langgraph@^1.5"
CHECKPOINT = "npm:@langchain/langgraph-checkpoint@^1"
LANGCHAIN = "npm:langchain@^1"
NODEMAILER = "npm:nodemailer@^6"  # Send email nodes with SMTP configured
TS_TYPES = {"string": "string", "number": "number", "integer": "number", "boolean": "boolean",
            "object": "Record<string, unknown>", "list": "unknown[]"}
REDUCERS = {"append": ("appendItems", "unknown[]", "[]"), "merge": ("mergeObjects", "Record<string, unknown>", "{}"),
            "add": ("addNumbers", "number", "0")}
WIDTH = 117
RULE = re.compile(r"// --- (.+?) -+")

KEYWORDS = {
    "break", "case", "catch", "class", "const", "continue", "debugger", "default", "delete", "do", "else", "enum", "export",
    "extends", "false", "finally", "for", "function", "if", "import", "in", "instanceof", "new", "null", "return", "super",
    "switch", "this", "throw", "true", "try", "typeof", "var", "void", "while", "with", "as", "implements", "interface",
    "let", "package", "private", "protected", "public", "static", "yield", "await", "async", "any", "boolean", "number",
    "string", "symbol", "type", "from", "of", "get", "set", "declare", "module", "namespace", "require", "never", "unknown",
    "object", "undefined", "arguments", "eval", "constructor", "keyof", "readonly", "infer", "is", "satisfies", "accessor"}
GLOBALS = {
    "console", "fetch", "JSON", "Math", "Object", "Array", "String", "Number", "Boolean", "Promise", "Error", "Date",
    "RegExp", "Map", "Set", "Symbol", "globalThis", "structuredClone", "AbortSignal", "prompt", "process", "Deno",
    "NaN", "Infinity", "parseInt", "parseFloat", "setTimeout", "Record", "Partial", "Response", "Request", "URL",
    "URLSearchParams", "performance"}
HELPERS = {
    "datasetCall", "datasetAgent", "datasetOperationId", "setupDatasets", "datasetStandalone", "datasetBackend",
    "datasetCliArgs", "datasetSetupRequested", "datasetIsMain", "datasetSetupFromCli", "DATASET_BINDINGS", "DATASET_FORMULAS",
    "basename", "realpathSync", "datasetConnectedBinding", "datasetConnectedContract", "datasetRelationTargets",
    "datasetDependencies", "datasetStorageGroups", "datasetLocalContract", "datasetTargetId", "datasetSqliteTransactions",
    "datasetLock", "datasetRequireTarget", "datasetSetEdge", "datasetLoadLinks", "datasetReadRow",
    "Annotation", "StateGraph", "START", "END", "Command", "interrupt", "MemorySaver", "InMemoryCache", "State", "Update",
    "env", "VAR_RE", "FILTER_RE", "ONE_VAR_RE", "FILTERS", "text", "value", "render", "renderArgs", "LLM_PROVIDER", "callLlmFallback", "failsOver", "offlineService", "httpRequest", "blockedAddress", "concatBytes", "HTTP_RUN_ID",
    "DECISION_MODEL", "mockLlm", "callLlm", "resolveModel", "norm", "escapeRe", "statePath", "pickBranch", "decide", "retrieve", "callMcpTool", "MCP_PROTOCOL", "managedOperation",
    "reviewApproval", "waitApproval", "notifyApproval", "approvalPost", "managedHttp", "managedBlocked", "ManagedUnknown",
    "sendEmail", "addresses", "EMAIL_RE", "EMAIL_RUN_ID", "nodemailer", "asUpdate", "buildGraph", "EXAMPLE_INPUT", "EXAMPLE_ANSWERS", "main", "graph", "pyJson",
    "browserCall", "bindBrowserUrl", "browserPrepare", "browserInterrupt", "browserDecide", "BROWSER_POLICY",
    "BrowserError", "SessionLost", "UnknownEffect", "sessions",
    "MAX_CALLS_PER_ROUND", "RESULT_CHARS", "STEP_CHARS", "JSON_TYPES", "WORDS", "Schema", "ToolSpec", "ToolCall", "ChatMessage",
    "AgentStep", "AgentChat", "agentTask", "mockAgent", "callAgent", "FileRecord", "isImage", "fileList", "withFiles", "filesNote", "callLlmFiles", "callLlmFilesFallback", "callAgentFiles", "checkArguments", "toolText", "shorten", "Question", "Message",
    "STORAGE_RUN_ID", "STORAGE_ALLOWED_EXTS", "STORAGE_ALLOWED_MIMES", "STORAGE_DEFAULT_MIMES", "STORAGE_MAX_WRITE_BYTES",
    "StorageConfig", "storageConfig", "storageExt", "storageCheckMeta", "storageWritePayload", "storageRequestJson",
    "storageListFiles", "storageReadFile", "storageWriteFile", "storageCall", "storageReadAttachment", "storageAgent",
    *(r[0] for r in REDUCERS.values())}


def lit(v: Any, indent: str = "") -> str:
    """A TypeScript literal for `v` (JSON); objects and lists that do not fit on one line get one item per line."""
    if isinstance(v, str): return json.dumps(v, ensure_ascii=False)
    if v is None: return "null"
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, (int, float)): return json.dumps(v) if v == v and abs(v) != float("inf") else "null"
    if isinstance(v, dict):
        items = [f"{lit(str(k))}: {lit(x, indent + '  ')}" for k, x in v.items()]
        one = "{" + ", ".join(items) + "}"
        if len(one) + len(indent) <= 100 and "\n" not in one: return one
        return "{\n" + "".join(f"{indent}  {i},\n" for i in items) + indent + "}"
    if isinstance(v, (list, tuple)):
        items = [lit(x, indent + "  ") for x in v]
        one = "[" + ", ".join(items) + "]"
        if len(one) + len(indent) <= 100 and "\n" not in one: return one
        return "[\n" + "".join(f"{indent}  {i},\n" for i in items) + indent + "]"
    return lit(str(v), indent)


def _doc(text: Any) -> str:
    """Text safe inside a // or /** */ comment."""
    return one_line(text).replace("*/", "* /")


def _rule(title: str) -> str:
    return f"// --- {title} ".ljust(WIDTH, "-")


def _js_regex(pattern: str) -> str:
    return pattern.replace("/", "\\/")


IMPORT_END = re.compile(r"""(?:\bfrom\s*["'][^"']+["']|^import\s*["'][^"']+["'])\s*;?\s*$""", re.S)


def split_imports(source: str) -> Tuple[List[str], List[str]]:
    """(top-level import statements, the rest) of a TypeScript Code node; `export` is dropped from the rest, since
    the code is inlined into a function body."""
    imports: List[str] = []; rest: List[str] = []; cur: List[str] = []
    for ln in source.rstrip("\n").split("\n"):
        if cur or re.match(r"import[\s{*\"']", ln):
            cur.append(ln)
            if IMPORT_END.search("\n".join(cur)): imports.append("\n".join(cur)); cur = []
            continue
        rest.append(re.sub(r"^export\s+(?:default\s+)?(?=(?:async\s+)?function|const|let|var|class|type|interface|enum)", "", ln))
    rest += cur
    while rest and not rest[0].strip(): rest.pop(0)
    return imports, rest



ENV = r'''
// --- Environment ---------------------------------------------------------------------------------------------
// Settings and credentials (LLM_PROVIDER, OPENAI_API_KEY, ...) are read from environment variables, never written in
// this file. Without --allow-env, Deno gives nothing, and the defaults apply. (--allow-read and --allow-sys=homedir
// let LangGraph.js locate and read its optional LangSmith config.)
function env(name: string): string | undefined {
  try {
    const g = globalThis as { process?: { env: Record<string, string | undefined> }; Deno?: { env: { get(n: string): string | undefined } } };
    return g.Deno ? g.Deno.env.get(name) : g.process?.env[name];
  } catch {
    return undefined;
  }
}
'''

TEMPLATES = r'''
// --- Templates -----------------------------------------------------------------------------------------------
// Prompts use {{ state.field }} references, as on the canvas. render() fills them in from the state: a path walks
// into objects and lists ({{ state.order.items.0 }}) and filters change the value ({{ state.name | upper }}).

const VAR_RE = /%(var)s/g;
const ONE_VAR_RE = /^%(var)s$/;
const FILTER_RE = /%(filter)s/g;

/** JSON as Python writes it (", " and ": "), so text matches the studio's. */
function pyJson(v: unknown): string {
  if (Array.isArray(v)) return "[" + v.map(pyJson).join(", ") + "]";
  if (v !== null && typeof v === "object") {
    return "{" + Object.entries(v).map(([k, x]) => JSON.stringify(k) + ": " + pyJson(x)).join(", ") + "}";
  }
  return JSON.stringify(v ?? null);
}

function text(v: unknown): string {
  return v === null || v === undefined ? "" : typeof v === "string" ? v : pyJson(v);
}

const FILTERS: Record<string, (v: unknown, arg: unknown) => unknown> = {
  upper: (v) => text(v).toUpperCase(),
  lower: (v) => text(v).toLowerCase(),
  trim: (v) => text(v).trim(),
  json: (v) => pyJson(v),
  length: (v) => typeof v === "string" || Array.isArray(v) ? v.length : v && typeof v === "object" ? Object.keys(v).length : 0,
  first: (v) => (typeof v === "string" || Array.isArray(v)) && v.length ? v[0] : null,
  last: (v) => (typeof v === "string" || Array.isArray(v)) && v.length ? v[v.length - 1] : null,
  default: (v, arg) => v === null || v === undefined || v === "" ? arg : v,
  join: (v, arg) => Array.isArray(v) ? v.map(text).join(String(arg ?? "")) : text(v),
  truncate: (v, arg) => {
    const s = text(v), n = Number(arg);
    return s.length <= n ? s : s.slice(0, Math.max(n - 1, 0)) + "…";
  },
};

function value(m: string[], state: object): unknown {
  let v: unknown = (state as Record<string, unknown>)[m[1]];
  for (const key of (m[2] || "").split(".").filter(Boolean)) {
    if (v !== null && typeof v === "object" && !Array.isArray(v)) {
      v = (v as Record<string, unknown>)[key];
    } else if (Array.isArray(v) && /^\d+$/.test(key) && Number(key) < v.length) {
      v = v[Number(key)];
    } else {
      v = null;
      break;
    }
  }
  for (const f of (m[3] || "").matchAll(FILTER_RE)) {
    const raw = f[2];
    const arg = raw === undefined ? null : /^["']/.test(raw) ? raw.slice(1, -1) : parseInt(raw, 10);
    v = FILTERS[f[1]](v, arg);
  }
  return v ?? null;
}

/** The template with each {{ state.x }} replaced by its value. */
function render(template: string, state: object): string {
  return (template || "").replace(VAR_RE, (...m: string[]) => text(value(m, state)));
}

/** render() inside objects and lists; a string that is exactly one reference keeps the value's type. */
function renderArgs(args: unknown, state: object): unknown {
  if (Array.isArray(args)) return args.map((v) => renderArgs(v, state));
  if (args !== null && typeof args === "object") {
    return Object.fromEntries(Object.entries(args).map(([k, v]) => [k, renderArgs(v, state)]));
  }
  if (typeof args === "string") {
    const m = ONE_VAR_RE.exec(args.trim());
    return m ? value(m, state) : render(args, state);
  }
  return args;
}
''' % {"var": _js_regex(VAR_RE.pattern), "filter": _js_regex(_ONE_FILTER.pattern)}

MODEL = r'''
// --- Model ---------------------------------------------------------------------------------------------------
// LLM nodes call callLlm(). Without configuration it is an offline mock: the file runs anywhere, for free, with the
// same answers every time (the studio's mock model). To call a real model, name the provider (any provider
// initChatModel knows) and set its API key; LangChain.js and the provider package are fetched on first use:
//     LLM_PROVIDER=openai OPENAI_API_KEY=sk-... deno run --allow-env --allow-read --allow-sys=homedir --allow-net workflow.ts
const LLM_PROVIDER = env("LLM_PROVIDER");

/** Offline answers: a category for classification prompts, else the last line of the prompt echoed back. */
function mockLlm(prompt: string, model: string): string {
  const p = prompt.toLowerCase();
  if (%(markers)s.some((k) => p.includes(k))) {
    const msg = p.includes("message:") ? p.split("message:").at(-1)! : p;
    if (%(order)s.some((k) => msg.includes(k))) return "order_status";
    if (%(refund)s.some((k) => msg.includes(k))) return "refund";
    return "general";
  }
  const tail = prompt.trim() ? prompt.trim().split(/\r?\n/).at(-1)! : "";
  return `[mock:${model}] Answer: ${[...tail].slice(0, 200).join("")}`;
}

/** [provider, initChatModel extras]. A set LLM_CRED_<n>_PROVIDER wins, even when LLM_PROVIDER is unset. */
function resolveModel(provider: string | undefined, slot?: string): [string | null, Record<string, string>] {
  if (slot) {
    const named = env(`${slot}_PROVIDER`);
    if (named) {
      const key = env(`${slot}_API_KEY`);
      if (!key) throw new Error(`LLM credential ${slot}: set ${slot}_API_KEY`);
      const kwargs: Record<string, string> = { apiKey: key };
      const base = env(`${slot}_BASE_URL`);
      if (base) kwargs.baseUrl = base;
      return [named, kwargs];
    }
  }
  if (!LLM_PROVIDER) return [null, {}];
  return [provider || LLM_PROVIDER, {}];
}

async function callLlm(prompt: string, model: string, provider?: string, slot?: string): Promise<string> {
  const [chosen, kwargs] = resolveModel(provider, slot);
  if (!chosen) return mockLlm(prompt, model);
  const { initChatModel } = await import("%(langchain)s");
  // deno-lint-ignore no-explicit-any
  const reply = await (await initChatModel(model, { modelProvider: chosen, ...kwargs } as any)).invoke(prompt);
  if (typeof reply.content === "string") return reply.content;
  return reply.content.map((b) => ("text" in b && typeof b.text === "string" ? b.text : "")).join("");
}
''' % {"langchain": LANGCHAIN, **{part: json.dumps(words, ensure_ascii=False) for part, words in CLASSIFY.items()}}  # mock words: app/locales


FALLBACK = r'''
// --- Model fallback ------------------------------------------------------------------------------------------
// An LLM node with a fallback model, as in the studio: the primary model first; only when it is unreachable, answers
// badly (HTTP 5xx) or is not found (HTTP 404) the fallback model, once. Other errors (a bad key, a refused request)
// stop the node. The fallback uses LLM_FALLBACK_PROVIDER, or LLM_PROVIDER; its key comes from the environment too.
// Offline (no LLM_PROVIDER and no slot provider) only the primary mock answers, as in a studio dry run.
// A set slot provider is used even when LLM_PROVIDER is unset; an unset slot keeps LLM_PROVIDER.
function failsOver(error: unknown): boolean {
  const e = error as { status?: unknown; statusCode?: unknown; response?: { status?: unknown }; name?: unknown; code?: unknown };
  const status = [e?.status, e?.statusCode, e?.response?.status].find((s) => typeof s === "number") as number | undefined;
  if (status !== undefined) return status === 404 || status >= 500;
  return ["APIConnectionError", "APIConnectionTimeoutError", "TimeoutError", "FetchError"].includes(String(e?.name)) ||
    ["ECONNREFUSED", "ECONNRESET", "ETIMEDOUT", "ENOTFOUND"].includes(String(e?.code));
}

async function callLlmFallback(prompt: string, model: string, fallback: string, slot?: string, fallbackSlot?: string): Promise<string> {
  if (!resolveModel(undefined, slot)[0]) return await callLlm(prompt, model, undefined, slot);
  try {
    return await callLlm(prompt, model, undefined, slot);
  } catch (error) {
    if (!failsOver(error)) throw error;
    console.error(`(model fallback) ${model} failed (${String((error as { name?: unknown })?.name ?? "Error")}); trying ${fallback}`);
  }
  return await callLlm(prompt, fallback, env("LLM_FALLBACK_PROVIDER") || LLM_PROVIDER, fallbackSlot);
}
'''

FILES = r'''
// --- Attachments ---------------------------------------------------------------------------------------------
// Files a chat sent with the message, for nodes with "Include attachments": a list of { name, type, text?, text_cut?,
// data_url? }. A document reaches the model as text after the prompt. An image reaches it only when its record carries
// a data_url ("data:image/png;base64,...") that you supply; otherwise the model gets a note.
type FileRecord = { name?: string; type?: string; text?: string; text_cut?: boolean; data_url?: string };

function isImage(f: FileRecord): boolean {
  return String(f.type ?? "").startsWith("image/");
}

function fileList(files: unknown): FileRecord[] {
  return Array.isArray(files) ? files.filter((f) => f !== null && typeof f === "object") : [];
}

/** [text, image parts] of one user message with its files. */
function withFiles(prompt: string, files: unknown): [string, unknown[]] {
  const text = [prompt];
  const images: unknown[] = [];
  for (const f of fileList(files)) {
    if (isImage(f)) {
      if (typeof f.data_url === "string" && f.data_url.startsWith("data:")) images.push({ type: "image_url", image_url: { url: f.data_url } });
      else text.push(`An image named ${f.name} was attached, but no image data was given.`);
    } else {
      const cut = f.text_cut ? " (cut)" : "";
      text.push(f.text ? `Attached document "${f.name}"${cut}:\n${f.text}` : `Attached document "${f.name}" has no text.`);
    }
  }
  return [text.filter((t) => t).join("\n\n"), images];
}

/** What the offline mock says it received: each file's kind and name. */
function filesNote(files: unknown): string {
  return "Attachments: " + fileList(files).map((f) => `${isImage(f) ? "image" : "document"} ${f.name}`).join(", ");
}

/** callLlm() with the files sent with the message. */
async function callLlmFiles(prompt: string, model: string, files: unknown, provider?: string, slot?: string): Promise<string> {
  const list = fileList(files);
  const [chosen, kwargs] = resolveModel(provider, slot);
  if (!chosen) return mockLlm(prompt, model) + (list.length ? `\n${filesNote(list)}` : "");
  const [text, images] = withFiles(prompt, list);
  const { initChatModel } = await import("%(langchain)s");
  const ask = images.length ? [{ role: "user", content: [{ type: "text", text }, ...images] }] : text;
  // deno-lint-ignore no-explicit-any
  const reply = await (await initChatModel(model, { modelProvider: chosen, ...kwargs } as any)).invoke(ask as any);
  if (typeof reply.content === "string") return reply.content;
  return reply.content.map((b) => ("text" in b && typeof b.text === "string" ? b.text : "")).join("");
}
''' % {"langchain": LANGCHAIN}

FALLBACK_FILES = r'''

/** callLlmFallback() for a message with files: the fallback model gets the same prompt and files, once. */
async function callLlmFilesFallback(prompt: string, model: string, fallback: string, files: unknown, slot?: string, fallbackSlot?: string): Promise<string> {
  if (!resolveModel(undefined, slot)[0]) return await callLlmFiles(prompt, model, files, undefined, slot);
  try {
    return await callLlmFiles(prompt, model, files, undefined, slot);
  } catch (error) {
    if (!failsOver(error)) throw error;
    console.error(`(model fallback) ${model} failed (${String((error as { name?: unknown })?.name ?? "Error")}); trying ${fallback}`);
  }
  return await callLlmFiles(prompt, fallback, files, env("LLM_FALLBACK_PROVIDER") || LLM_PROVIDER, fallbackSlot);
}
'''

ROUTING = r'''
// --- Routing -------------------------------------------------------------------------------------------------
const PUNCTUATION = /^[\s!"#$%&'()*+,\-./:;<=>?@[\\\]^_`{|}~]+|[\s!"#$%&'()*+,\-./:;<=>?@[\\\]^_`{|}~]+$/g;

function norm(x: string): string {
  return x.trim().replace(PUNCTUATION, "").toLowerCase();
}

function escapeRe(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function statePath(state: Record<string, unknown>, path: string): unknown {
  const parts = path.split(".").filter(Boolean);
  if (!parts.length) return undefined;
  let cur: unknown = Object.prototype.hasOwnProperty.call(state, parts[0]) ? state[parts[0]] : undefined;
  for (const key of parts.slice(1)) {
    if (Array.isArray(cur) && /^\d+$/.test(key)) {
      const idx = Number(key);
      if (idx >= cur.length) return undefined;
      cur = cur[idx];
    } else if (cur !== null && typeof cur === "object" && !Array.isArray(cur) && Object.prototype.hasOwnProperty.call(cur, key)) {
      cur = (cur as Record<string, unknown>)[key];
    } else {
      return undefined;
    }
  }
  return cur;
}

/** The label `value` names: an exact match, then a match ignoring case, spaces and punctuation, then the longest
 * label found in it as a whole word. null when no label (or two equally long ones) matches. */
function pickBranch(value: string, labels: string[]): string | null {
  if (labels.includes(value)) return value;
  for (const label of labels) if (norm(label) && norm(label) === norm(value)) return label;
  const word = (k: string) => new RegExp(`(?<![\\p{L}\\p{N}_])${escapeRe(norm(k))}(?![\\p{L}\\p{N}_])`, "u");
  const hits = labels.filter((k) => norm(k) && word(k).test(value.toLowerCase()));
  if (!hits.length) return null;
  const best = Math.max(...hits.map((k) => norm(k).length));
  const top = hits.filter((k) => norm(k).length === best);
  return top.length === 1 ? top[0] : null;
}
'''

DECIDE = r'''
// --- Decisions -----------------------------------------------------------------------------------------------
// In Superstep a Decision node asks TypeSafe's Jev model typed questions. Here the mock answers offline (the first
// option named in the text, the lowest score, 0.5 for yes/no); with LLM_PROVIDER set, callLlm() answers instead.
const DECISION_MODEL = env("DECISION_MODEL") ?? "gpt-4o-mini";

type Question = { id: string; type: string; instructions: string; options?: string[]; levels?: string[]; field?: string };

/** The answer to one question: an option label ("choice"), a level index ("score") or 0 to 1 ("noul"). */
async function decide(text: string, question: Question, slot?: string): Promise<unknown> {
  const { type: kind, instructions } = question;
  const offline = !resolveModel(undefined, slot)[0];
  if (kind === "choice") {
    const labels = question.options ?? [];
    if (offline) {
      const low = text.toLowerCase();
      return labels.find((x) => new RegExp(`(?<![\\p{L}\\p{N}_])${escapeRe(x.toLowerCase())}(?![\\p{L}\\p{N}_])`, "u").test(low)) ?? labels[0];
    }
    const reply = await callLlm(`${instructions}\n\nText:\n${text}\n\nAnswer with one of: ${labels.join(", ")}`, DECISION_MODEL, undefined, slot);
    return pickBranch(reply.trim(), labels) ?? labels[0];
  }
  if (offline) return kind === "score" ? 0.0 : 0.5;
  const reply = kind === "score"
    ? await callLlm(`${instructions}\n\nText:\n${text}\n\nLevels:\n${(question.levels ?? []).map((l, i) => `${i}: ${l}`).join("\n")}\n\nAnswer with the level number.`, DECISION_MODEL, undefined, slot)
    : await callLlm(`${instructions}\n\nText:\n${text}\n\nHow likely is it true, from 0 to 1? Answer with a number.`, DECISION_MODEL, undefined, slot);
  const found = /\d+(?:\.\d+)?/.exec(reply);
  return found ? parseFloat(found[0]) : 0.0;
}
'''
