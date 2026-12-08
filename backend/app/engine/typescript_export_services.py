"""TypeScript export runtime snippets for HTTP, Studio service stubs, and reducers."""
from .typescript_export_templates import NODEMAILER

HTTP = r'''
// --- HTTP ------------------------------------------------------------------------------------------------------
// HTTP Tool requests keep the studio's safeguards: http(s) only; private, loopback, link-local, reserved, multicast
// and unspecified addresses are refused unless STUDIO_HTTP_TOOL_ALLOW_PRIVATE=1; redirects are never followed;
// user:password@ in the URL is sent as Basic auth, not in the URL. Each request carries an Idempotency-Key from
// SUPERSTEP_RUN_ID (random per process when unset), the node and the request, so a retried request repeats its key.
// As in the studio, the host is resolved once, every address is checked, and the connection goes to that checked
// address (no second lookup a DNS rebind could change); the Host header, TLS SNI and certificate check keep the name.
// Node's http(s) modules make the request (Deno supports them too); Deno needs --allow-net.
const HTTP_RUN_ID = env("SUPERSTEP_RUN_ID") || crypto.randomUUID();

async function httpRequest(node: string, method: string, url: string, body?: string): Promise<unknown> {
  let target: URL;
  try {
    target = new URL(url);
  } catch {
    throw new Error(`${node}: only http(s) URLs can be called, not ${JSON.stringify(url.slice(0, 100))}`);
  }
  if (!["http:", "https:"].includes(target.protocol) || !target.hostname) {
    throw new Error(`${node}: only http(s) URLs can be called, not ${JSON.stringify(url.slice(0, 100))}`);
  }
  const host = target.hostname.replace(/^\[|\]$/g, "");
  const dns = (await import("node:dns")).default;
  const found = await dns.promises.lookup(host, { all: true, verbatim: true }).catch(() => []);
  const addresses = found.map((a) => ({ address: a.address, family: a.family }));
  if (!addresses.length) throw new Error(`${node}: cannot resolve ${JSON.stringify(host)}`);
  if (addresses.some((a) => blockedAddress(a.address)) && env("STUDIO_HTTP_TOOL_ALLOW_PRIVATE") !== "1") {
    throw new Error(`${node}: ${host} is a private address; set STUDIO_HTTP_TOOL_ALLOW_PRIVATE=1 to allow it`);
  }
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (target.username) {
    headers.Authorization = "Basic " + btoa(`${decodeURIComponent(target.username)}:${decodeURIComponent(target.password)}`);
    target.username = ""; target.password = "";
  }
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify([HTTP_RUN_ID, node, method, target.href, body ?? null])));
  headers["Idempotency-Key"] = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
  const pin = addresses[0];  // the checked address: the request never resolves the name again
  const https = target.protocol === "https:";
  type Res = { on(event: string, listener: (chunk: Uint8Array) => void): void };
  type Req = { on(event: string, listener: (error: Error) => void): void; destroy(error: Error): void; end(data?: Uint8Array): void };
  const lib = (https ? (await import("node:https")).default : (await import("node:http")).default) as unknown as
    { request(options: Record<string, unknown>, onResponse: (res: Res) => void): Req };
  const data = body ? new TextEncoder().encode(body) : undefined;
  if (data) headers["Content-Length"] = String(data.byteLength);
  const raw = await new Promise<string>((resolve, reject) => {
    const req = lib.request({
      protocol: target.protocol, hostname: host, port: target.port || (https ? 443 : 80), path: target.pathname + target.search,
      method, headers, agent: false, timeout: 30_000, ...(https ? { servername: host } : {}),
      lookup: (_name: string, options: { all?: boolean }, done: (...a: unknown[]) => void) =>
        options?.all ? done(null, [pin]) : done(null, pin.address, pin.family),
    }, (res) => {
      const chunks: Uint8Array[] = [];
      res.on("data", (c: Uint8Array) => chunks.push(c));
      res.on("end", () => resolve(new TextDecoder().decode(concatBytes(chunks))));
      res.on("error", reject as unknown as (chunk: Uint8Array) => void);
    });
    req.on("timeout", () => req.destroy(new Error(`${node}: the request timed out after 30 s`)));
    req.on("error", reject);
    req.end(data);
  });
  try {
    return JSON.parse(raw);
  } catch {
    return raw;
  }
}

function concatBytes(chunks: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(chunks.reduce((n, c) => n + c.byteLength, 0));
  let at = 0;
  for (const c of chunks) { out.set(c, at); at += c.byteLength; }
  return out;
}
'''

NET = r'''
/** A private, loopback, link-local, reserved, multicast or unspecified address (as the studio's core/net.blocked). */
function blockedAddress(ip: string): boolean {
  const v4 = ip.startsWith("::ffff:") && ip.includes(".") ? ip.slice(7) : ip;
  if (/^\d+\.\d+\.\d+\.\d+$/.test(v4)) {
    const [a, b, c] = v4.split(".").map(Number);
    return a === 0 || a === 10 || a === 127 || a >= 224 || (a === 100 && b >= 64 && b <= 127) || (a === 169 && b === 254) ||
      (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 192 && b === 0 && (c === 0 || c === 2)) ||
      (a === 198 && (b === 18 || b === 19)) || (a === 198 && b === 51 && c === 100) || (a === 203 && b === 0 && c === 113);
  }
  const x = ip.toLowerCase();
  return x === "::" || x === "::1" || /^f[cd]/.test(x) || /^fe[89ab]/.test(x) || x.startsWith("ff") || x.startsWith("2001:db8") ||
    x.startsWith("::ffff:") || x.startsWith("64:ff9b:") || x.startsWith("100::");
}
'''

OFFLINE_SERVICE = r'''
/** Offline example mode (LLM_PROVIDER unset): like the studio's mock run, a Studio service gives an empty result and
 * says so on stderr. With LLM_PROVIDER set the run is real, so an unimplemented service stops it instead of returning
 * a made-up value. */
function offlineService(kind: string, name: string): void {
  if (env("LLM_PROVIDER")) {
    throw new Error(`${kind} ${JSON.stringify(name)} uses a Superstep service that is not exported: implement it ` +
      "(see the TODO above) before running with LLM_PROVIDER set");
  }
  console.error(`(offline mock) ${kind} ${JSON.stringify(name)} is not implemented: empty result`);
}
'''

STUBS = {
    "retrieve": r'''
/** Retriever nodes (and Agent knowledge tools) search a Superstep knowledge base. This file asks your Superstep
 * server, so the chunks and scores are the studio's own: POST <SUPERSTEP_URL>/api/knowledge-bases/<id>/search.
 * Configure with environment variables (never written here): SUPERSTEP_URL, SUPERSTEP_TOKEN (a Bearer token of a
 * user who can read the knowledge base) and <PREFIX>_ID, the knowledge base id, for each prefix listed above.
 * Not configured: an empty list in offline mock mode (LLM_PROVIDER unset), an error when LLM_PROVIDER is set. */
async function retrieve(prefix: string, query: string, topK: number): Promise<unknown[]> {
  const base = env("SUPERSTEP_URL"), token = env("SUPERSTEP_TOKEN"), kid = env(`${prefix}_ID`);
  const missing = ([["SUPERSTEP_URL", base], ["SUPERSTEP_TOKEN", token], [`${prefix}_ID`, kid]] as const).filter(([, v]) => !v).map(([n]) => n);
  if (missing.length) {
    if (env("LLM_PROVIDER")) throw new Error(`Knowledge base search ${prefix}: set ${missing.join(", ")} to search it`);
    console.error(`(offline mock) Knowledge base search ${JSON.stringify(query.slice(0, 60))}: ${missing.join(", ")} not set: empty result`);
    return [];
  }
  let status = 0;
  let body: { success?: boolean; data?: unknown; error?: { code?: unknown; message?: unknown } | null };
  try {
    const r = await fetch(`${base!.replace(/\/+$/, "")}/api/knowledge-bases/${kid}/search`, { method: "POST", redirect: "manual",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: JSON.stringify({ query, top_k: topK }),
      signal: AbortSignal.timeout(30_000) });
    status = r.status;
    body = await r.json();
  } catch (error) {
    throw new Error(`Knowledge base search ${prefix}: no answer from ${base} (${String((error as { name?: unknown })?.name ?? "Error")})`);
  }
  if (!body?.success) {
    const e = body?.error ?? {};
    throw new Error(`Knowledge base search ${prefix}: ${String(e.code ?? `HTTP ${status}`)} ${String(e.message ?? "").slice(0, 200)}`.trimEnd());
  }
  return Array.isArray(body.data) ? body.data : [];
}
''',
    "managed_operation": r'''
/** Placeholder for a Superstep managed connection. No external action is performed.
 * TODO: implement this tool with your own credentials, operation tracking,
 * idempotency and reconciliation before running the exported workflow.
 * Studio connection settings and secrets are deliberately not exported. */
async function managedOperation(tool: string, args: unknown): Promise<never> {
  void tool, args;
  throw new Error("Managed connection placeholder: implement the tool before running it");
}
''',
    "call_mcp_tool": r'''
/** MCP nodes call a tool on an MCP server, as Superstep does: one short Streamable HTTP session (initialize,
 * tools/call). Each server is configured only by environment variables (never by this file), with its prefix
 * MCP_SERVER_<n> (see MCP servers above): <PREFIX>_URL, the server's Streamable HTTP address, and optionally <PREFIX>_HEADERS, a JSON object of headers such
 * as {"Authorization": "Bearer ..."}. The URL is your own configuration: it is called as given, without redirects.
 * Not configured: null in offline mock mode (LLM_PROVIDER unset), an error when LLM_PROVIDER is set. */
async function callMcpTool(prefix: string, tool: string, args: unknown): Promise<unknown> {
  const url = env(`${prefix}_URL`);
  if (!url) {
    if (env("LLM_PROVIDER")) throw new Error(`MCP tool ${JSON.stringify(tool)}: set ${prefix}_URL to the server's Streamable HTTP address to call it`);
    console.error(`(offline mock) MCP tool ${JSON.stringify(tool)}: ${prefix}_URL is not set: empty result`);
    return null;
  }
  let extra: Record<string, string>;
  try {
    const parsed = JSON.parse(env(`${prefix}_HEADERS`) || "{}");
    if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error();
    extra = Object.fromEntries(Object.entries(parsed).map(([k, v]) => [k, String(v)]));
  } catch {
    throw new Error(`${prefix}_HEADERS must be a JSON object`);
  }
  let session: string | null = null;
  const rpc = async (message: { id?: number; method: string; [k: string]: unknown }): Promise<Record<string, unknown> | null> => {
    let r: Response;
    try {
      r = await fetch(url, { method: "POST", body: JSON.stringify(message), redirect: "manual", signal: AbortSignal.timeout(30_000),
        headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream", "MCP-Protocol-Version": MCP_PROTOCOL,
          ...extra, ...(session ? { "Mcp-Session-Id": session } : {}) } });
    } catch (error) {
      throw new Error(`MCP server ${prefix}: connection failed (${String((error as { name?: unknown })?.name ?? "Error")})`);
    }
    const raw = await r.text();
    if (r.status >= 300) throw new Error(`MCP server ${prefix}: HTTP ${r.status}`);
    session = r.headers.get("mcp-session-id") ?? session;
    if (message.id === undefined || r.status === 202) return null;
    const found: unknown[] = (r.headers.get("content-type") ?? "").includes("text/event-stream")
      ? raw.split(/\r?\n/).filter((l) => l.startsWith("data:") && l.slice(5).trim()).map((l) => JSON.parse(l.slice(5)))
      : raw ? [JSON.parse(raw)] : [];
    const reply = found.find((m) => m !== null && typeof m === "object" && (m as { id?: unknown }).id === message.id) as
      { result?: Record<string, unknown>; error?: { message?: unknown } } | undefined;
    if (!reply) throw new Error(`MCP server ${prefix}: no response to ${message.method}`);
    if (reply.error !== undefined) throw new Error(`MCP server ${prefix}: ${message.method}: ${String(reply.error?.message ?? JSON.stringify(reply.error)).slice(0, 300)}`);
    return reply.result ?? {};
  };
  let result: Record<string, unknown>;
  try {
    await rpc({ jsonrpc: "2.0", id: 1, method: "initialize",
      params: { protocolVersion: MCP_PROTOCOL, capabilities: {}, clientInfo: { name: "superstep-export", version: "1.0" } } });
    await rpc({ jsonrpc: "2.0", method: "notifications/initialized" });
    result = (await rpc({ jsonrpc: "2.0", id: 2, method: "tools/call", params: { name: tool, arguments: args } })) ?? {};
  } finally {
    if (session) {
      await fetch(url, { method: "DELETE", redirect: "manual", headers: { ...extra, "Mcp-Session-Id": session } })
        .then((r) => r.body?.cancel()).catch(() => {});
    }
  }
  const content = Array.isArray(result.content) ? result.content as { type?: unknown; text?: unknown }[] : [];
  const texts = content.filter((c) => c?.type === "text").map((c) => String(c.text ?? ""));
  if (result.isError) throw new Error(`MCP tool ${JSON.stringify(tool)} failed: ${(texts.join("\n") || "the tool reported an error").slice(0, 500)}`);
  if (result.structuredContent !== undefined && result.structuredContent !== null) return result.structuredContent;
  if (texts.length && texts.length === content.length) {
    try {
      return JSON.parse(texts.join("\n"));
    } catch {
      return texts.join("\n");
    }
  }
  return content;
}
''',
    "send_email": r'''
function addresses(value: unknown): string[] {
  const items = Array.isArray(value) ? value : [value];
  return items.filter((x) => x !== null && x !== undefined && x !== "")
    .flatMap((x) => String(x).split(/[,;\n]/)).map((p) => p.trim()).filter(Boolean);
}

type Message = { to: string[]; cc: string[]; bcc: string[]; subject: string; body: string; node: string; sends: boolean };
const EMAIL_RE = /^[^@\s<>,;"]+@[^@\s<>,;"]+\.[^@\s<>,;"]+$/;
const EMAIL_RUN_ID = env("SUPERSTEP_RUN_ID") || crypto.randomUUID();

/** Send email nodes, as in the studio: a node with an SMTP credential in Superstep sends; one without makes a dry run
 * (prints the message, returns what would have been sent). Sending uses nodemailer and environment variables only
 * (never this file): SMTP_HOST, SMTP_FROM, and optionally SMTP_PORT (587, or 465 with ssl), SMTP_SECURITY (starttls,
 * the default and required; ssl; or none), SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM_NAME. As in the studio the host is
 * resolved once, private addresses are refused unless STUDIO_SMTP_ALLOW_PRIVATE=1, and the connection goes to the
 * checked address (TLS still checks the name). Not configured: a dry run offline (LLM_PROVIDER unset), else an error. */
async function sendEmail(message: Message): Promise<Record<string, unknown>> {
  const rcpt = [...new Set([...message.to, ...message.cc, ...message.bcc])];
  if (!rcpt.length) throw new Error(`Send email ${message.node}: no recipient`);
  const bad = rcpt.filter((a) => !EMAIL_RE.test(a));
  if (bad.length) throw new Error(`Send email ${message.node}: ${JSON.stringify(bad[0].slice(0, 100))} is not an e-mail address`);
  const head = { to: message.to, cc: message.cc, bcc: message.bcc, subject: message.subject.slice(0, 998) };
  const host = env("SMTP_HOST"), sender = env("SMTP_FROM");
  if (!message.sends || !host || !sender) {
    const missing = ([["SMTP_HOST", host], ["SMTP_FROM", sender]] as const).filter(([, v]) => !v).map(([n]) => n).join(", ");
    if (message.sends && env("LLM_PROVIDER")) throw new Error(`Send email ${message.node}: set ${missing} to send it`);
    const why = message.sends ? `${missing} not set` : "no SMTP credential on this node in the studio";
    console.error(`(offline mock) Send email ${JSON.stringify(message.subject.slice(0, 60))}: dry run, ${why}`);
    console.log(`(e-mail not sent) to ${message.to.join(", ")}: ${message.subject}`);
    return { sent: false, dry_run: true, ...head, message_id: null, preview: message.body.slice(0, 2000) };
  }
  const security = (env("SMTP_SECURITY") || "starttls").toLowerCase();
  if (!["starttls", "ssl", "none"].includes(security)) throw new Error("SMTP_SECURITY must be starttls, ssl or none");
  const port = Number(env("SMTP_PORT") || (security === "ssl" ? 465 : 587));
  const dns = (await import("node:dns")).default;
  const found = await dns.promises.lookup(host, { all: true, verbatim: true }).catch(() => []);
  if (!found.length) throw new Error(`Send email ${message.node}: cannot resolve ${host}`);
  if (found.some((a) => blockedAddress(a.address)) && env("STUDIO_SMTP_ALLOW_PRIVATE") !== "1") {
    throw new Error(`Send email ${message.node}: ${host} is a private address; set STUDIO_SMTP_ALLOW_PRIVATE=1 to allow it`);
  }
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify([EMAIL_RUN_ID, message.node, rcpt, message.subject, message.body])));
  const key = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
  const mid = `<${key}@${sender.split("@").pop()}>`;  // the same run and message keep the same Message-ID
  // deno-lint-ignore no-explicit-any
  const nodemailer: any = (await import("%(nodemailer)s")).default;
  const transport = nodemailer.createTransport({
    host: found[0].address, port, secure: security === "ssl", requireTLS: security === "starttls", ignoreTLS: security === "none",
    tls: { servername: host }, connectionTimeout: 20_000, greetingTimeout: 20_000, socketTimeout: 20_000,
    ...(env("SMTP_USERNAME") ? { auth: { user: env("SMTP_USERNAME"), pass: env("SMTP_PASSWORD") || "" } } : {}),
  });
  const name = env("SMTP_FROM_NAME");
  let info: { rejected?: unknown[] };
  try {
    info = await transport.sendMail({ from: name ? { name, address: sender } : sender, to: message.to, cc: message.cc, bcc: message.bcc,
      subject: message.subject.split(/\s+/).filter(Boolean).join(" ").slice(0, 998), text: message.body, messageId: mid,
      envelope: { from: sender, to: rcpt } });
  } catch (error) {
    throw new Error(`Send email ${message.node}: ${String((error as Error)?.message ?? error).slice(0, 200)}`);
  } finally {
    transport.close();
  }
  return { sent: true, dry_run: false, ...head, message_id: mid, refused: (info.rejected ?? []).map(String).sort() };
}
''' % {"nodemailer": NODEMAILER},
}

REDUCER_CODE = {
    "append": r'''
/** Reducer "append": a list that collects every value written to it, from parallel branches too. */
function appendItems(current: unknown, next: unknown): unknown[] {
  const list = current === null || current === undefined ? [] : Array.isArray(current) ? current : [current];
  return list.concat(Array.isArray(next) ? next : next === null || next === undefined ? [] : [next]);
}
''',
    "merge": r'''
/** Reducer "merge": a shallow merge of objects; later keys win. */
function mergeObjects(current: unknown, next: unknown): Record<string, unknown> {
  const obj = (x: unknown) => (x !== null && typeof x === "object" && !Array.isArray(x) ? x : {});
  return { ...obj(current), ...obj(next) };
}
''',
    "add": r'''
/** Reducer "add": the sum of every number written to it. */
function addNumbers(current: unknown, next: unknown): number {
  const num = (x: unknown) => (typeof x === "number" ? x : 0);
  return num(current) + num(next);
}
''',
}
