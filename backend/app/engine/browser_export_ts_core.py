"""Core standalone TypeScript browser runtime helpers."""

TS_RUNTIME_CORE = r'''
// Secrets are read from the environment at run time. BROWSER_POLICY has no tokens, passwords or cookies.
const MUTATING = new Set(["click", "fill", "upload", "download", "evaluate"]);
const OBSERVED = new Set(["click", "fill", "extract", "upload", "download", "evaluate"]);
const sessions = new Map<string, Session>();

class BrowserError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.name = "BrowserError";
    this.code = code;
  }
}

class SessionLost extends BrowserError {
  constructor(message = "session lost") {
    super("session_lost", message);
    this.name = "SessionLost";
  }
}

class UnknownEffect extends BrowserError {
  constructor(message = "unknown effect") {
    super("unknown_effect", message);
    this.name = "UnknownEffect";
  }
}

class Page {
  url = "";
  html = "";
  generation = 0;
  observation: string | null = null;
  elements: Array<{ element_id: string; role: string; text: string; tag: string; href: string }> = [];
  values: Record<string, unknown> = {};
}

class Session {
  tail: Promise<void> = Promise.resolve();
  seq = 0;
  active = 0;
  peak = 0;
  page = new Page();
  touched = nowSeconds();
  started = this.touched;
  actions = 0;
  browser: PwBrowser | null = null;
  context: PwContext | null = null;
  live: PwPage | null = null;
  navError: BrowserError | null = null;
  documents = 0;

  async exclusive<T>(fn: () => Promise<T>): Promise<T> {
    const previous = this.tail;
    let release: () => void = () => {};
    this.tail = new Promise((resolve) => { release = resolve; });
    await previous;
    this.active += 1;
    this.peak = Math.max(this.peak, this.active);
    try {
      return await fn();
    } finally {
      this.active -= 1;
      this.touched = nowSeconds();
      release();
    }
  }
}

function nowSeconds(): number {
  return Date.now() / 1000;
}

function envGet(name: string): string {
  if (!name) return "";
  const fromProcess = typeof process !== "undefined" && process.env ? process.env[name] : undefined;
  if (fromProcess) return fromProcess;
  const deno = (globalThis as { Deno?: { env?: { get(name: string): string | undefined } } }).Deno;
  return deno?.env?.get(name) || "";
}

function envPop(name: string): void {
  if (typeof process !== "undefined" && process.env) delete process.env[name];
  const deno = (globalThis as { Deno?: { env?: { delete?(name: string): void } } }).Deno;
  try { deno?.env?.delete?.(name); } catch { /* Deno without --allow-env */ }
}

function driverName(): string {
  return (envGet("SUPERSTEP_BROWSER_DRIVER") || "memory").trim().toLowerCase();
}

function takeFault(): string {
  const value = envGet("SUPERSTEP_BROWSER_FAULT") || "";
  if (value) envPop("SUPERSTEP_BROWSER_FAULT");
  return value.trim().toLowerCase();
}

function approved(answer: unknown): boolean {
  if (answer === true) return true;
  return !!answer && typeof answer === "object" && (answer as { approved?: unknown }).approved === true;
}

function publicArgs(args: Record<string, unknown> | null): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(args || {})) {
    if (key === "value" || key === "script" || key === "expression" || key === "source_id") out[key] = "[redacted]";
    else if (key === "url" && typeof value === "string") {
      try {
        const parts = new URL(value);
        out[key] = `${parts.protocol}//${parts.hostname || ""}`;
      } catch {
        out[key] = "";
      }
    } else out[key] = value;
  }
  return out;
}

async function browserInterrupt(alias: string, tool: string, args: Record<string, unknown>): Promise<boolean> {
  const loaded = await import(__LANGGRAPH_SPEC__);
  const answer = await loaded.interrupt({ browser: alias, tool, arguments: publicArgs(args) });
  return approved(answer);
}

let browserDecide = async (alias: string, tool: string, args: Record<string, unknown>): Promise<unknown> => {
  return browserInterrupt(alias, tool, args);
};

function bindBrowserUrl(binding: { source?: string; value?: string } | null, args: Record<string, unknown> | null, state: object): Record<string, unknown> {
  const arguments_ = args && typeof args === "object" ? { ...args } : {};
  const source = (binding && binding.source) || "model";
  if (source === "model") return arguments_;
  if ("url" in arguments_) throw new BrowserError("override", "A bound URL cannot be overridden by model arguments");
  let value = "";
  if (source === "fixed") value = (binding && binding.value) || "";
  else if (source === "state") value = render(String((binding && binding.value) || ""), state);
  else return arguments_;
  if (!value.trim()) throw new BrowserError("missing_url", "Bound URL is missing");
  return { ...arguments_, url: value };
}

function selectTarget(target: Record<string, unknown> | null, state: object): [string, string] {
  const field = String((target && target.observation_field) || "");
  const result = (state as Record<string, unknown>)[field];
  if (!result || typeof result !== "object" || (result as { status?: unknown }).status !== "confirmed") {
    throw new BrowserError("missing_target", "Browser recipe target is missing or ambiguous");
  }
  const observation = (result as { observation?: { observation_id?: string; elements?: Array<{ role?: string; text?: string; element_id?: string }> } }).observation || {};
  const elements = observation.elements || [];
  const role = target ? target.role : undefined;
  const text = target ? target.text : undefined;
  const matches = elements.filter((item) => item.role === role && (text === undefined || text === null || item.text === text));
  if (matches.length !== 1 || !observation.observation_id) {
    throw new BrowserError("missing_target", "Browser recipe target is missing or ambiguous");
  }
  return [observation.observation_id, String(matches[0].element_id || "")];
}

function browserPrepare(tool: string, args: Record<string, unknown> | null, target: Record<string, unknown> | null, targets: Record<string, Record<string, unknown>> | null, state: object): Record<string, unknown> {
  const arguments_ = { ...(args || {}) };
  if ((tool === "click" || tool === "fill") && target && typeof target === "object") {
    const [observation, element] = selectTarget(target, state);
    arguments_.observation_id = observation;
    arguments_.element_id = element;
  } else if (tool === "extract" && targets && typeof targets === "object") {
    const fields: Record<string, string> = {};
    let observation: string | null = null;
    for (const [name, item] of Object.entries(targets)) {
      const [current, element] = selectTarget(item, state);
      if (observation !== null && observation !== current) throw new BrowserError("stale_observation", "Browser recipe observation changed");
      observation = current;
      fields[name] = element;
    }
    arguments_.observation_id = observation;
    arguments_.fields = fields;
  }
  return arguments_;
}

function policyFor(alias: string): Record<string, unknown> {
  const table = BROWSER_POLICY as Record<string, Record<string, unknown>>;
  const item = table ? table[alias] : undefined;
  if (!item || typeof item !== "object") throw new BrowserError("missing_policy", "No browser policy for this alias");
  return item;
}

function originOf(url: string): string {
  let parts: URL;
  try { parts = new URL(url); } catch { throw new BrowserError("whitelist_denied", "URL scheme or userinfo is not allowed"); }
  const scheme = parts.protocol === "https:" ? "https" : parts.protocol === "http:" ? "http" : "";
  if (!scheme || !parts.hostname || parts.username || parts.password) {
    throw new BrowserError("whitelist_denied", "URL scheme or userinfo is not allowed");
  }
  const port = parts.port ? Number(parts.port) : (scheme === "https" ? 443 : 80);
  const host = parts.hostname.toLowerCase().replace(/\.$/, "");
  const bracket = host.includes(":") ? `[${host}]` : host;
  const suffix = (scheme === "http" && port === 80) || (scheme === "https" && port === 443) ? "" : `:${port}`;
  return `${scheme}://${bracket}${suffix}`;
}

function allowedOrigin(policy: Record<string, unknown>, url: string): string {
  const origin = originOf(url);
  const allowed: string[] = [];
  for (const item of (policy.allowed_origins as unknown[]) || []) {
    try { allowed.push(originOf(String(item))); } catch { /* skip a stored origin that is not an http(s) URL */ }
  }
  if (!allowed.includes(origin)) throw new BrowserError("whitelist_denied", "URL origin is not on the whitelist");
  return origin;
}

function privateHost(host: string): boolean {
  if (!host || host.toLowerCase() === "localhost") return true;
  const ipv4 = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(host);
  if (ipv4) {
    const a = Number(ipv4[1]);
    const b = Number(ipv4[2]);
    if (a === 0 || a === 10 || a === 127 || a >= 224) return true;
    if (a === 169 && b === 254) return true;
    if (a === 172 && b >= 16 && b <= 31) return true;
    if (a === 192 && (b === 168 || b === 0)) return true;
    if (a === 100 && b >= 64 && b <= 127) return true;
    if (a === 198 && (b === 18 || b === 19)) return true;
    if (a === 203 && b === 0) return true;
    return false;
  }
  const lower = host.toLowerCase();
  if (lower === "::1" || lower === "::") return true;
  if (lower.startsWith("fe80:") || lower.startsWith("fc") || lower.startsWith("fd")) return true;
  return false;
}

function requirePublic(url: string): void {
  let host = "";
  try { host = new URL(url).hostname || ""; } catch { host = ""; }
  if (privateHost(host)) throw new BrowserError("private_address", "Playwright and Browserless refuse non-global addresses");
}

function checkSecrets(policy: Record<string, unknown>): void {
  const env = (policy.env || {}) as Record<string, string>;
  if (policy.provider === "browserless") {
    if (!envGet(env.endpoint) || !envGet(env.token)) {
      throw new BrowserError("token_missing", "Browserless endpoint and token must be set in the environment");
    }
  }
  const proxy = (policy.proxy || {}) as Record<string, string>;
  if (proxy.mode === "custom" && proxy.auth === "basic") {
    if (!envGet(env.proxy_username) || !envGet(env.proxy_password)) {
      throw new BrowserError("proxy_credentials_missing", "Proxy username and password must be set in the environment");
    }
  }
  if (policy.profile && !envGet(env.profile)) {
    throw new BrowserError("profile_missing", "profile state is not in the export; set " + String(env.profile || "SUPERSTEP_BROWSER_PROFILE"));
  }
}

function attr(attrs: string, name: string): string {
  for (const quote of ['"', "'"]) {
    const pattern = "\\b" + name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\s*=\\s*" + quote + "([^" + quote + "]*)" + quote;
    const match = new RegExp(pattern, "i").exec(attrs || "");
    if (match) return match[1];
  }
  return "";
}

function clean(text: string): string {
  return (text || "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
}

function roleOf(tag: string, attrs: string): string {
  if (tag === "a") return "link";
  if (tag === "button") return "button";
  if (tag === "input") {
    const kind = (attr(attrs, "type") || "text").toLowerCase();
    return kind === "submit" || kind === "button" ? "button" : "textbox";
  }
  if (tag === "textarea") return "textbox";
  if (tag === "h1") return "heading";
  return "paragraph";
}

function labelOf(tag: string, attrs: string, inner: string): string {
  if (tag === "input") return attr(attrs, "aria-label") || attr(attrs, "placeholder") || attr(attrs, "value") || "";
  return clean(inner);
}

function elementsOf(html: string): Page["elements"] {
  const specs: Array<[string, RegExp]> = [
    ["a", /<a\b([^>]*)>(.*?)<\/a>/gis],
    ["button", /<button\b([^>]*)>(.*?)<\/button>/gis],
    ["input", /<input\b([^>]*)\/?>/gis],
    ["textarea", /<textarea\b([^>]*)>(.*?)<\/textarea>/gis],
    ["h1", /<h1\b([^>]*)>(.*?)<\/h1>/gis],
    ["p", /<p\b([^>]*)>(.*?)<\/p>/gis],
  ];
  const found: Array<[number, string, string, string, string]> = [];
  for (const [tag, pattern] of specs) {
    for (const match of html.matchAll(pattern)) {
      const attrs = match[1] || "";
      const inner = match[2] || "";
      const role = attr(attrs, "role") || roleOf(tag, attrs);
      found.push([match.index || 0, tag, attrs, role.slice(0, 80), labelOf(tag, attrs, inner).slice(0, 1000)]);
    }
  }
  found.sort((a, b) => a[0] - b[0]);
  return found.map((item, index) => {
    const rawId = attr(item[2], "id");
    const elementId = /^[A-Za-z0-9_.:-]+$/.test(rawId) ? rawId : `e${index + 1}`;
    return { element_id: elementId, role: item[3], text: item[4], tag: item[1], href: attr(item[2], "href") };
  });
}

function titleOf(html: string): string {
  const match = /<title[^>]*>(.*?)<\/title>/is.exec(html || "");
  return match ? clean(match[1]) : "";
}

function bodyText(html: string): string {
  const match = /<body[^>]*>(.*)<\/body>/is.exec(html || "");
  return clean(match ? match[1] : html);
}

function observationOf(page: Page): Record<string, unknown> {
  let origin = "";
  if (page.url) {
    try { origin = originOf(page.url); } catch { origin = ""; }
  }
  return {
    observation_id: page.observation,
    page_generation: page.generation,
    origin,
    text: bodyText(page.html).slice(0, 16000),
    elements: page.elements.map((item) => ({ element_id: item.element_id, role: item.role, text: item.text })),
  };
}

function ok(tool: string, seq: number, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return { status: "confirmed", operation: tool, sequence: seq, ...extra };
}

async function readLimited(response: Response): Promise<string> {
  const reader = response.body ? response.body.getReader() : null;
  if (!reader) return "";
  const chunks: Uint8Array[] = [];
  let total = 0;
  while (total < 200000) {
    const step = await reader.read();
    if (step.done) break;
    chunks.push(step.value);
    total += step.value.length;
  }
  await reader.cancel().catch(() => {});
  const bytes = new Uint8Array(Math.min(total, 200000));
  let offset = 0;
  for (const chunk of chunks) {
    const take = Math.min(chunk.length, bytes.length - offset);
    bytes.set(chunk.subarray(0, take), offset);
    offset += take;
    if (offset >= bytes.length) break;
  }
  return new TextDecoder().decode(bytes);
}

async function httpGet(url: string, policy: Record<string, unknown>): Promise<string> {
  allowedOrigin(policy, url);
  const timeout = Math.max(1, Math.floor(Number(policy.action_timeout_ms || 30000) / 1000));
  let response: Response;
  try {
    response = await fetch(url, {
      redirect: "manual",
      headers: { "User-Agent": "superstep-export-browser" },
      signal: AbortSignal.timeout(timeout * 1000),
    });
  } catch (error) {
    if (error instanceof BrowserError) throw error;
    throw new BrowserError("fetch_failed", "fetch failed");
  }
  if (response.status === 0 || (response.status >= 300 && response.status < 400)) {
    throw new BrowserError("whitelist_denied", "redirect is not followed");
  }
  return readLimited(response);
}

'''
