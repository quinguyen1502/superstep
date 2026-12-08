"""Generated TypeScript managed-connection runtime helpers."""

TS_MANAGED = r'''
// --- Managed connections ---------------------------------------------------------------------------------
// Settings and secrets are JSON environment variables MANAGED_<n>_SETTINGS and MANAGED_<n>_SECRETS. The adapter
// name is written; the Studio server id and the secret values are not. Targets are resolved once and pinned
// (STUDIO_MCP_ALLOW_PRIVATE=1 allows a private address). Redirects are never followed. The Google token URL is
// always https://oauth2.googleapis.com/token. SUPERSTEP_MANAGED_STATE (default .superstep-managed-state.json)
// remembers an outcome. Not configured: a dry run when LLM_PROVIDER is unset, an error naming the variables when it is set.
class ManagedUnknown extends Error {}

async function managedOperation(tool: string, args: unknown, prefix?: string, adapter?: string): Promise<unknown> {
  // TODO: implement this tool with your own credentials, operation tracking,
  // idempotency and reconciliation before running the exported workflow.
  // Studio connection settings and secrets are deliberately not exported.
  // A call without a prefix is a Managed connection placeholder.
  if (typeof prefix !== "string" || !prefix || typeof adapter !== "string" || !adapter) {
    throw new Error("Managed connection placeholder: implement the tool before running it");
  }
  if (args === null || typeof args !== "object" || Array.isArray(args)) throw new Error(`Managed connection ${prefix}: arguments must be an object`);
  const arguments_ = args as Record<string, unknown>;
  const settingsRaw = env(prefix + "_SETTINGS"), secretsRaw = env(prefix + "_SECRETS");
  if (!settingsRaw || !secretsRaw) {
    const missing = [settingsRaw ? "" : prefix + "_SETTINGS", secretsRaw ? "" : prefix + "_SECRETS"].filter(Boolean);
    if (env("LLM_PROVIDER")) throw new Error(`Managed connection ${prefix}: set ${missing.join(", ")}`);
    console.error(`(offline mock) Managed connection ${adapter} ${JSON.stringify(tool)}: ${missing.join(", ")} not set: dry run`);
    return { outcome: "dry_run", tool };
  }
  let settings: Record<string, unknown>, secrets: Record<string, unknown>;
  try {
    settings = JSON.parse(settingsRaw); secrets = JSON.parse(secretsRaw);
  } catch { throw new Error(`Managed connection ${prefix}: SETTINGS and SECRETS must be JSON objects`); }
  if (settings === null || typeof settings !== "object" || Array.isArray(settings) || secrets === null || typeof secrets !== "object" || Array.isArray(secrets)) {
    throw new Error(`Managed connection ${prefix}: SETTINGS and SECRETS must be JSON objects`);
  }
  const state = await managedLoad();
  if (!state || !(await managedSave(state))) throw new Error(`Managed connection ${prefix}: cannot write ${managedStatePath()}`);
  const key = await managedKey(prefix, tool);
  const fingerprint = await managedDigest(JSON.stringify(arguments_));
  const row = state[key];
  if (row !== null && typeof row === "object") {
    const stored = row as Record<string, unknown>;
    if (stored.fingerprint !== fingerprint) throw new Error(`Managed connection ${prefix}: ${tool} conflicts with a stored operation`);
    if (stored.outcome === "unknown") throw new Error(`Managed connection ${prefix}: ${tool} outcome is unknown and is not retried`);
    return stored.result;
  }
  let result: Record<string, unknown>;
  try {
    result = await managedDispatch(adapter, tool, settings, secrets, arguments_, key);
  } catch (error) {
    if (error instanceof ManagedUnknown) {
      state[key] = { fingerprint, outcome: "unknown" };
      await managedSave(state);
      throw new Error(`Managed connection ${prefix}: ${tool} outcome is unknown and is not retried`);
    }
    throw error;
  }
  state[key] = { fingerprint, outcome: result.outcome || "confirmed", result };
  if (!(await managedSave(state))) throw new Error(`Managed connection ${prefix}: cannot write ${managedStatePath()}`);
  return result;
}

function managedStatePath(): string {
  return env("SUPERSTEP_MANAGED_STATE") || ".superstep-managed-state.json";
}

async function managedLoad(): Promise<Record<string, unknown> | null> {
  const fs = await import("node:fs/promises");
  try {
    const data = JSON.parse(await fs.readFile(managedStatePath(), "utf8"));
    return data !== null && typeof data === "object" && !Array.isArray(data) ? data as Record<string, unknown> : {};
  } catch (error) {
    if ((error as { code?: string }).code === "ENOENT") return {};
    return null;
  }
}

async function managedSave(data: Record<string, unknown>): Promise<boolean> {
  const fs = await import("node:fs/promises");
  const path = managedStatePath();
  try {
    await fs.writeFile(path + ".tmp", JSON.stringify(data));
    await fs.rename(path + ".tmp", path);
    return true;
  } catch { return false; }
}

async function managedDigest(text: string): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
  return [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function managedKey(prefix: string, tool: string): Promise<string> {
  return (await managedDigest(JSON.stringify([env("SUPERSTEP_RUN_ID") || "local", prefix, tool]))).slice(0, 32);
}

function managedBlocked(ip: string): boolean {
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

async function managedHttp(method: string, url: string, headers: Record<string, string>, body?: Uint8Array): Promise<{ status: number; body: Uint8Array }> {
  let target: URL;
  try { target = new URL(url); } catch { throw new Error("Managed connection: only http(s) URLs can be called"); }
  if (!["http:", "https:"].includes(target.protocol) || !target.hostname) throw new Error("Managed connection: only http(s) URLs can be called");
  const host = target.hostname.replace(/^\[|\]$/g, "");
  const dns = await import("node:dns");
  const found = await dns.promises.lookup(host, { all: true, verbatim: true }).catch(() => []);
  if (!found.length) throw new Error(`Managed connection: cannot resolve ${host}`);
  if (found.some((item) => managedBlocked(item.address)) && env("STUDIO_MCP_ALLOW_PRIVATE") !== "1") {
    throw new Error(`Managed connection: ${host} is a private address; set STUDIO_MCP_ALLOW_PRIVATE=1 to allow it`);
  }
  const pin = found[0];
  const https = target.protocol === "https:";
  const lib = (https ? await import("node:https") : await import("node:http")) as unknown as {
    request(options: Record<string, unknown>, onResponse: (res: { statusCode?: number; on(event: string, listener: (chunk?: Uint8Array) => void): void }) => void): { on(event: string, listener: (error: Error) => void): void; destroy(error: Error): void; end(data?: Uint8Array): void };
  };
  const hdrs: Record<string, string> = { Host: target.host, ...headers };
  if (body) hdrs["Content-Length"] = String(body.byteLength);
  try {
    const result = await new Promise<{ status: number; body: Uint8Array }>((resolve, reject) => {
      const req = lib.request({
        protocol: target.protocol, hostname: host, port: target.port || (https ? 443 : 80), path: target.pathname + target.search,
        method, headers: hdrs, agent: false, timeout: 20_000, ...(https ? { servername: host } : {}),
        lookup: (_name: string, options: { all?: boolean }, done: (...parts: unknown[]) => void) =>
          options?.all ? done(null, [{ address: pin.address, family: pin.family }]) : done(null, pin.address, pin.family),
      }, (res) => {
        const chunks: Uint8Array[] = [];
        res.on("data", (chunk?: Uint8Array) => { if (chunk) chunks.push(chunk); });
        res.on("end", () => {
          const out = new Uint8Array(chunks.reduce((n, c) => n + c.byteLength, 0));
          let at = 0;
          for (const chunk of chunks) { out.set(chunk, at); at += chunk.byteLength; }
          resolve({ status: res.statusCode ?? 0, body: out });
        });
        res.on("error", () => reject(new ManagedUnknown()));
      });
      req.on("timeout", () => req.destroy(new ManagedUnknown()));
      req.on("error", () => reject(new ManagedUnknown()));
      req.end(body);
    });
    if (result.body.byteLength > 262144) throw new ManagedUnknown();
    return result;
  } catch (error) {
    if (error instanceof ManagedUnknown) throw error;
    throw new ManagedUnknown();
  }
}

function managedJson(status: number, body: Uint8Array): unknown {
  if (status === 408 || status >= 500 || status === 202) throw new ManagedUnknown();
  if (status < 200 || status >= 300) throw new Error(`Managed connection: HTTP ${status}`);
  try { return JSON.parse(new TextDecoder().decode(body)); } catch { throw new ManagedUnknown(); }
}

async function managedDispatch(adapter: string, tool: string, settings: Record<string, unknown>, secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  const fns: Record<string, (tool: string, settings: Record<string, unknown>, secrets: Record<string, unknown>, args: Record<string, unknown>, key: string) => Promise<Record<string, unknown>>> = {
    telegram: managedTelegram, slack: managedSlack, whatsapp: managedWhatsapp, teams: managedTeams,
    http_api: managedHttpApi, email: managedEmail, google_sheets: managedSheets, google_drive: managedDrive, web: managedWeb,
  };
  const fn = fns[adapter];
  if (!fn) throw new Error(`Managed connection: unknown adapter ${adapter}`);
  return fn(tool, settings, secrets, args, key);
}

async function managedPostJson(url: string, payload: unknown, headers: Record<string, string> = {}): Promise<{ status: number; body: Uint8Array }> {
  return managedHttp("POST", url, { "Content-Type": "application/json", ...headers }, new TextEncoder().encode(JSON.stringify(payload)));
}

async function managedTelegram(tool: string, settings: Record<string, unknown>, secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  if (tool !== "send_message") throw new Error(`Managed connection telegram: unknown tool ${tool}`);
  const token = String(secrets.bot_token ?? ""), chat = String(settings.chat_id ?? "");
  if (!token || !/^-?\d{1,20}$/.test(chat)) throw new Error("Managed connection telegram: settings.chat_id and secrets.bot_token are required");
  const text = args.text;
  if (typeof text !== "string" || !text || text.length > 4000) throw new Error("Managed connection telegram: text is required");
  const base = (env("TELEGRAM_API_URL") || "https://api.telegram.org").replace(/\/+$/, "");
  const { status, body } = await managedPostJson(`${base}/bot${token}/sendMessage`, { chat_id: chat, text, disable_web_page_preview: true });
  const data = managedJson(status, body) as { ok?: boolean; result?: { message_id?: unknown } };
  if (data?.ok !== true || typeof data.result?.message_id !== "number") throw new ManagedUnknown();
  return { outcome: "confirmed", operation_id: key, message_id: data.result.message_id };
}

async function managedSlack(tool: string, settings: Record<string, unknown>, secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  if (tool !== "send_message") throw new Error(`Managed connection slack: unknown tool ${tool}`);
  const token = String(secrets.bot_token ?? ""), channel = String(settings.destination_channel ?? "");
  if (!token || !/^[CGD][A-Z0-9]{2,20}$/.test(channel)) throw new Error("Managed connection slack: settings.destination_channel and secrets.bot_token are required");
  const text = args.text;
  if (typeof text !== "string" || !text || text.length > 4000) throw new Error("Managed connection slack: text is required");
  const base = (env("SLACK_API_URL") || "https://slack.com/api").replace(/\/+$/, "");
  const { status, body } = await managedPostJson(base + "/chat.postMessage", { channel, text, mrkdwn: false, unfurl_links: false, unfurl_media: false }, { Authorization: "Bearer " + token });
  const data = managedJson(status, body) as { ok?: boolean; ts?: unknown };
  if (data?.ok !== true || typeof data.ts !== "string") throw new ManagedUnknown();
  return { outcome: "confirmed", operation_id: key, delivery: "accepted", ts: data.ts };
}

async function managedWhatsapp(tool: string, settings: Record<string, unknown>, secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  if (tool !== "send_message") throw new Error(`Managed connection whatsapp: unknown tool ${tool}`);
  const phone = String(secrets.phone_number_id ?? ""), token = String(secrets.access_token ?? ""), recipient = String(settings.recipient_phone ?? "");
  if (!phone || !token || !/^[1-9]\d{5,19}$/.test(recipient)) throw new Error("Managed connection whatsapp: recipient, phone_number_id and access_token are required");
  const text = args.text;
  if (typeof text !== "string" || !text) throw new Error("Managed connection whatsapp: text is required");
  const base = (env("WHATSAPP_API_URL") || "https://graph.facebook.com/v21.0").replace(/\/+$/, "");
  const { status, body } = await managedPostJson(`${base}/${phone}/messages`, { messaging_product: "whatsapp", to: recipient, type: "text", text: { body: text, preview_url: false } }, { Authorization: "Bearer " + token });
  const data = managedJson(status, body) as { error?: unknown; messages?: { id?: unknown }[] };
  const mid = data.messages?.length === 1 ? data.messages[0].id : null;
  if (data.error || typeof mid !== "string") throw new ManagedUnknown();
  return { outcome: "confirmed", operation_id: key, delivery: "accepted", message_id: mid };
}

async function managedTeams(tool: string, _settings: Record<string, unknown>, secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  if (tool !== "send_message") throw new Error(`Managed connection teams: unknown tool ${tool}`);
  const url = String(secrets.webhook_url ?? ""), text = args.text;
  if (!url.startsWith("https://") || typeof text !== "string" || !text) throw new Error("Managed connection teams: secrets.webhook_url and text are required");
  const { status } = await managedPostJson(url, { type: "message", attachments: [{ contentType: "application/vnd.microsoft.card.adaptive", content: { type: "AdaptiveCard", version: "1.4", body: [{ type: "TextBlock", text, wrap: true }] } }] });
  if (status === 408 || status >= 500 || status === 202) throw new ManagedUnknown();
  if (status < 200 || status >= 300) throw new Error(`Managed connection teams: HTTP ${status}`);
  return { outcome: "confirmed", operation_id: key, delivery: "accepted" };
}

async function managedHttpApi(tool: string, settings: Record<string, unknown>, secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  let specs: unknown;
  try { specs = JSON.parse(String(settings.tools_json ?? "[]")); } catch { throw new Error("Managed connection http_api: settings.tools_json must be JSON"); }
  const spec = (Array.isArray(specs) ? specs : []).find((item) => item !== null && typeof item === "object" && (item as Record<string, unknown>).name === tool) as Record<string, unknown> | undefined;
  if (!spec) throw new Error(`Managed connection http_api: unknown tool ${tool}`);
  const method = String(spec.method ?? "GET").toUpperCase();
  if (!["GET", "POST", "PUT", "PATCH", "DELETE"].includes(method)) throw new Error(`Managed connection http_api: method ${method} is not allowed`);
  const path = String(spec.path ?? "/").startsWith("/") ? String(spec.path ?? "/") : "/" + String(spec.path ?? "");
  const base = String(settings.base_url ?? "").replace(/\/+$/, "");
  const extra = secrets.headers !== null && typeof secrets.headers === "object" && !Array.isArray(secrets.headers) ? secrets.headers as Record<string, unknown> : {};
  const headers: Record<string, string> = {};
  for (const [name, value] of Object.entries(extra)) headers[name] = String(value);
  headers["Idempotency-Key"] = key;
  const raw = method === "GET" ? undefined : new TextEncoder().encode(JSON.stringify(args));
  if (raw) headers["Content-Type"] = "application/json";
  const { status, body } = await managedHttp(method, base + path, headers, raw);
  if (status === 408 || status >= 500 || status === 202) throw new ManagedUnknown();
  if (status < 200 || status >= 300) throw new Error(`Managed connection http_api: HTTP ${status}`);
  let parsed: unknown = null;
  if (body.byteLength) { try { parsed = JSON.parse(new TextDecoder().decode(body)); } catch { parsed = new TextDecoder().decode(body).slice(0, 4000); } }
  return { outcome: "confirmed", operation_id: key, result: parsed };
}

async function managedEmail(tool: string, settings: Record<string, unknown>, _secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  if (tool !== "send_email") throw new Error(`Managed connection email: unknown tool ${tool}`);
  const recipients = String(settings.recipients ?? "").split(/[,;\n]/).map((part) => part.trim()).filter(Boolean);
  if (!recipients.length || recipients.some((item) => !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(item))) throw new Error("Managed connection email: settings.recipients must be e-mail addresses");
  const host = env("SMTP_HOST"), sender = env("SMTP_FROM");
  if (!host || !sender) {
    if (env("LLM_PROVIDER")) throw new Error("Managed connection email: set SMTP_HOST and SMTP_FROM");
    console.error("(offline mock) Managed connection email: SMTP_HOST not set: dry run");
    return { outcome: "dry_run", tool };
  }
  const text = args.text;
  if (typeof text !== "string" || !text) throw new Error("Managed connection email: text is required");
  const security = (env("SMTP_SECURITY") || "starttls").toLowerCase();
  if (!["starttls", "ssl", "none"].includes(security)) throw new Error("SMTP_SECURITY must be starttls, ssl or none");
  const port = Number(env("SMTP_PORT") || (security === "ssl" ? 465 : 587));
  const dns = await import("node:dns");
  const found = await dns.promises.lookup(host, { all: true, verbatim: true }).catch(() => []);
  if (!found.length) throw new Error(`Managed connection email: cannot resolve ${host}`);
  if (found.some((item) => managedBlocked(item.address)) && env("STUDIO_SMTP_ALLOW_PRIVATE") !== "1") {
    throw new Error(`Managed connection email: ${host} is a private address; set STUDIO_SMTP_ALLOW_PRIVATE=1 to allow it`);
  }
  const subject = String(args.subject ?? "Superstep").replace(/\s+/g, " ").slice(0, 998);
  const message = `From: ${sender}\r\nTo: ${recipients.join(", ")}\r\nSubject: ${subject}\r\nMessage-ID: <${key}@${sender.split("@").at(-1)}>\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n${text.replace(/\n/g, "\r\n").replace(/^\./gm, "..")}\r\n.\r\n`;
  const net = await import("node:net");
  const tls = await import("node:tls");
  await new Promise<void>((resolve, reject) => {
    const fail = () => reject(new ManagedUnknown());
    const socket = security === "ssl"
      ? tls.connect({ host: found[0].address, port, servername: host }, () => undefined)
      : net.connect({ host: found[0].address, port });
    let stage = "banner";
    let buffer = "";
    const send = (line: string) => socket.write(line + "\r\n");
    socket.setTimeout(20_000);
    socket.on("timeout", fail);
    socket.on("error", fail);
    socket.on("data", (chunk: Uint8Array) => {
      buffer += new TextDecoder().decode(chunk);
      if (!/\r?\n$/.test(buffer)) return;
      const lines = buffer.split(/\r?\n/).filter(Boolean);
      buffer = "";
      const code = Number(lines.at(-1)?.slice(0, 3));
      if (code >= 400) return fail();
      if (stage === "banner") { stage = "ehlo"; send("EHLO superstep"); }
      else if (stage === "ehlo" && security === "starttls") { stage = "tls"; send("STARTTLS"); }
      else if (stage === "tls") {
        const secure = tls.connect({ socket, servername: host }, () => { stage = "ehlo2"; send("EHLO superstep"); });
        secure.on("error", fail);
        secure.on("data", socket.listeners("data")[0] as (chunk: Uint8Array) => void);
      } else if (stage === "ehlo" || stage === "ehlo2") {
        const user = env("SMTP_USERNAME");
        if (user) { stage = "auth"; send("AUTH LOGIN"); }
        else { stage = "mail"; send(`MAIL FROM:<${sender}>`); }
      } else if (stage === "auth") { stage = "user"; send(btoa(env("SMTP_USERNAME") || "")); }
      else if (stage === "user") { stage = "pass"; send(btoa(env("SMTP_PASSWORD") || "")); }
      else if (stage === "pass") { stage = "mail"; send(`MAIL FROM:<${sender}>`); }
      else if (stage === "mail") { stage = "rcpt"; send(`RCPT TO:<${recipients[0]}>`); }
      else if (stage === "rcpt") { stage = "data"; send("DATA"); }
      else if (stage === "data") { stage = "body"; socket.write(message, () => { stage = "quit"; send("QUIT"); }); }
      else if (stage === "quit") { socket.end(); resolve(); }
    });
  });
  return { outcome: "confirmed", operation_id: key, delivery: "accepted" };
}

async function managedGoogleToken(raw: string, scope: string): Promise<string> {
  const spec = "jsonwebtoken";
  let jwt: { sign(payload: Record<string, unknown>, key: string, options: Record<string, unknown>): string };
  try { jwt = (await import(spec)).default; } catch { throw new Error("Managed Google connection: install PyJWT and cryptography"); }
  let account: { client_email?: string; private_key?: string };
  try { account = JSON.parse(raw); } catch { throw new Error("Managed Google connection: the secret is not a service-account JSON"); }
  if (!account.client_email || !account.private_key) throw new Error("Managed Google connection: the secret is not a service-account JSON");
  const now = Math.floor(Date.now() / 1000);
  const assertion = jwt.sign({ iss: account.client_email, scope, aud: "https://oauth2.googleapis.com/token", iat: now, exp: now + 3600 }, account.private_key, { algorithm: "RS256" });
  const form = new URLSearchParams({ grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion });
  const { status, body } = await managedHttp("POST", "https://oauth2.googleapis.com/token", { "Content-Type": "application/x-www-form-urlencoded" }, new TextEncoder().encode(form.toString()));
  const data = managedJson(status, body) as { access_token?: unknown };
  if (typeof data.access_token !== "string" || !data.access_token) throw new ManagedUnknown();
  return data.access_token;
}

async function managedSheets(tool: string, settings: Record<string, unknown>, secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  if (tool !== "append_row") throw new Error(`Managed connection google_sheets: unknown tool ${tool}`);
  const sheet = String(settings.sheet_name ?? ""), spreadsheet = String(settings.spreadsheet_id ?? "");
  if (!sheet || !/^[A-Za-z0-9_-]{10,200}$/.test(spreadsheet)) throw new Error("Managed connection google_sheets: spreadsheet_id and sheet_name are required");
  const values = args.values;
  if (!Array.isArray(values) || !values.length) throw new Error("Managed connection google_sheets: values are required");
  const token = await managedGoogleToken(String(secrets.service_account ?? ""), "https://www.googleapis.com/auth/spreadsheets");
  const area = `'${sheet.replaceAll("'", "''")}'!A:${String.fromCharCode(65 + values.length)}`;
  const url = `https://sheets.googleapis.com/v4/spreadsheets/${spreadsheet}/values/${encodeURIComponent(area)}:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS`;
  const { status, body } = await managedPostJson(url, { majorDimension: "ROWS", values: [[...values, key]] }, { Authorization: "Bearer " + token });
  const data = managedJson(status, body) as { updates?: { updatedRows?: unknown; updatedRange?: unknown } };
  if (data.updates?.updatedRows !== 1) throw new ManagedUnknown();
  return { outcome: "confirmed", operation_id: key, updated_range: data.updates.updatedRange ?? null };
}

async function managedDrive(tool: string, settings: Record<string, unknown>, secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  if (!["list_files", "get_file", "read_text_file", "create_text_file"].includes(tool)) throw new Error(`Managed connection google_drive: unknown tool ${tool}`);
  const folder = String(settings.folder_id ?? "");
  if (!/^[A-Za-z0-9_-]{10,200}$/.test(folder)) throw new Error("Managed connection google_drive: settings.folder_id is required");
  const token = await managedGoogleToken(String(secrets.google_credentials ?? secrets.service_account ?? ""), "https://www.googleapis.com/auth/drive");
  const headers = { Authorization: "Bearer " + token };
  const folderRes = await managedHttp("GET", `https://www.googleapis.com/drive/v3/files/${folder}?supportsAllDrives=true&fields=id,mimeType,trashed,driveId`, headers);
  const meta = managedJson(folderRes.status, folderRes.body) as { mimeType?: string; trashed?: boolean; driveId?: string };
  if (meta.mimeType !== "application/vnd.google-apps.folder" || meta.trashed !== false) throw new Error("Managed connection google_drive: the folder is not usable");
  if (tool === "create_text_file" && !meta.driveId) throw new Error("Managed connection google_drive: creating a file needs a Shared Drive folder");
  if (tool === "list_files") {
    const query = encodeURIComponent(`'${folder}' in parents and trashed = false`);
    const listed = await managedHttp("GET", `https://www.googleapis.com/drive/v3/files?supportsAllDrives=true&includeItemsFromAllDrives=true&pageSize=100&fields=files(id,name,mimeType)&q=${query}`, headers);
    const data = managedJson(listed.status, listed.body) as { files?: unknown };
    return { outcome: "confirmed", operation_id: key, files: Array.isArray(data.files) ? data.files : [] };
  }
  if (tool === "create_text_file") {
    const name = args.name, content = args.content;
    if (typeof name !== "string" || !name || typeof content !== "string") throw new Error("Managed connection google_drive: name and content are required");
    const createdRes = await managedPostJson("https://www.googleapis.com/drive/v3/files?supportsAllDrives=true", { name, parents: [folder], mimeType: "text/plain", appProperties: { studio_operation: key } }, headers);
    const created = managedJson(createdRes.status, createdRes.body) as { id?: unknown };
    if (typeof created.id !== "string") throw new ManagedUnknown();
    const uploaded = await managedHttp("PATCH", `https://www.googleapis.com/upload/drive/v3/files/${created.id}?uploadType=media&supportsAllDrives=true`, { ...headers, "Content-Type": "text/plain" }, new TextEncoder().encode(content));
    if (uploaded.status === 408 || uploaded.status >= 500 || uploaded.status === 202) throw new ManagedUnknown();
    if (uploaded.status < 200 || uploaded.status >= 300) throw new Error(`Managed connection google_drive: HTTP ${uploaded.status}`);
    return { outcome: "confirmed", operation_id: key, file_id: created.id, content_stored: true };
  }
  const fileId = String(args.file_id ?? "");
  if (!/^[A-Za-z0-9_-]{10,200}$/.test(fileId)) throw new Error("Managed connection google_drive: file_id is required");
  if (tool === "get_file") {
    const got = await managedHttp("GET", `https://www.googleapis.com/drive/v3/files/${fileId}?supportsAllDrives=true&fields=id,name,mimeType,parents`, headers);
    return { outcome: "confirmed", operation_id: key, file: managedJson(got.status, got.body) };
  }
  const read = await managedHttp("GET", `https://www.googleapis.com/drive/v3/files/${fileId}?alt=media&supportsAllDrives=true`, headers);
  if (read.status === 408 || read.status >= 500) throw new ManagedUnknown();
  if (read.status < 200 || read.status >= 300) throw new Error(`Managed connection google_drive: HTTP ${read.status}`);
  return { outcome: "confirmed", operation_id: key, text: new TextDecoder().decode(read.body).slice(0, 65536) };
}

async function managedWeb(tool: string, settings: Record<string, unknown>, _secrets: Record<string, unknown>, args: Record<string, unknown>, key: string): Promise<Record<string, unknown>> {
  if (tool !== "fetch_url" && tool !== "read_page") throw new Error(`Managed connection web: unknown tool ${tool}`);
  const url = String(args.url ?? settings.url ?? "");
  if (!url.startsWith("https://") && !(url.startsWith("http://") && env("STUDIO_MCP_ALLOW_PRIVATE") === "1")) throw new Error("Managed connection web: url must be https");
  const { status, body } = await managedHttp("GET", url, { Accept: "text/plain,text/html" });
  if (status === 408 || status >= 500) throw new ManagedUnknown();
  if (status < 200 || status >= 300) throw new Error(`Managed connection web: HTTP ${status}`);
  const text = new TextDecoder().decode(body).replace(/<(script|style)[^>]*>[\s\S]*?<\/\1>/gi, " ").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
  return { outcome: "confirmed", operation_id: key, text: text.slice(0, 8000) };
}
'''
