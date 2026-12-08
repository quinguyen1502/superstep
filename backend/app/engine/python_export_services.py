"""Python export runtime snippets for HTTP, Studio service stubs, and reducers."""

HTTP = '''

# --- HTTP ------------------------------------------------------------------------------------------------------
# HTTP Tool requests keep the studio's safeguards: http(s) only; private, loopback, link-local, reserved, multicast
# and unspecified addresses are refused unless STUDIO_HTTP_TOOL_ALLOW_PRIVATE=1; redirects are never followed;
# user:password@ in the URL is sent as Basic auth, not in the URL. Each request carries an Idempotency-Key from
# SUPERSTEP_RUN_ID (random per process when unset), the node and the request, so a retried request repeats its key.
# As in the studio, the host is resolved once, every address is checked, and the connection goes to that checked
# address (no second lookup a DNS rebind could change); the Host header, TLS SNI and certificate check keep the name.
HTTP_RUN_ID = os.environ.get("SUPERSTEP_RUN_ID") or os.urandom(8).hex()


def http_request(node: str, method: str, url: str, body: str, params: Optional[dict] = None) -> Any:
    target = httpx.URL(url)
    if target.scheme not in ("http", "https") or not target.host:
        raise ValueError(f"{node}: only http(s) URLs can be called, not {url[:100]!r}")
    try:
        infos = socket.getaddrinfo(target.host, target.port or (443 if target.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except OSError as error:
        raise ValueError(f"{node}: cannot resolve {target.host!r}") from error
    addresses = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]
    if not addresses:
        raise ValueError(f"{node}: cannot resolve {target.host!r}")
    blocked = [a for a in addresses if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified]
    if blocked and os.environ.get("STUDIO_HTTP_TOOL_ALLOW_PRIVATE") != "1":
        raise PermissionError(f"{node}: {target.host} is a private address; set STUDIO_HTTP_TOOL_ALLOW_PRIVATE=1 to allow it")
    auth = (target.username, target.password) if target.username else None
    clean = target.copy_with(username=None, password=None)
    key = hashlib.sha256(json.dumps([HTTP_RUN_ID, node, method, str(clean), params, body]).encode()).hexdigest()[:32]
    pinned = clean.copy_with(host=str(addresses[0]))  # connect to the checked address, never resolve again
    headers = {"Content-Type": "application/json", "Idempotency-Key": key, "Host": clean.netloc.decode("ascii")}
    with httpx.Client(timeout=30, follow_redirects=False) as client:
        request = client.build_request(method, pinned, params=params or None, content=body.encode() or None, headers=headers,
                                       extensions={"sni_hostname": target.host} if target.scheme == "https" else {})
        response = client.send(request, auth=auth)
    try:
        return response.json()
    except ValueError:
        return response.text
'''

OFFLINE_SERVICE = '''

def offline_service(kind: str, name: str) -> bool:
    """Offline example mode (LLM_PROVIDER unset): like the studio's mock run, a Studio service gives an empty result
    and says so on stderr. With LLM_PROVIDER set the run is real, so an unimplemented service stops it instead of
    returning a made-up value."""
    if os.environ.get("LLM_PROVIDER"):
        raise NotImplementedError(f"{kind} {name!r} uses a Superstep service that is not exported: implement it "
                                  "(see the TODO above) before running with LLM_PROVIDER set")
    print(f"(offline mock) {kind} {name!r} is not implemented: empty result", file=sys.stderr)
    return True
'''

STUBS = {
    "retrieve": '''

def retrieve(prefix: str, query: str, top_k: int) -> list:
    """Retriever nodes (and Agent knowledge tools) search a Superstep knowledge base. This file asks your Superstep
    server, so the chunks and scores are the studio's own: POST <SUPERSTEP_URL>/api/knowledge-bases/<id>/search.
    Configure with environment variables (never written here): SUPERSTEP_URL, SUPERSTEP_TOKEN (a Bearer token of a
    user who can read the knowledge base) and <PREFIX>_ID, the knowledge base id, for each prefix listed above.
    Not configured: an empty list in offline mock mode (LLM_PROVIDER unset), an error when LLM_PROVIDER is set."""
    base, token, kid = os.environ.get("SUPERSTEP_URL"), os.environ.get("SUPERSTEP_TOKEN"), os.environ.get(f"{prefix}_ID")
    missing = [n for n, v in (("SUPERSTEP_URL", base), ("SUPERSTEP_TOKEN", token), (f"{prefix}_ID", kid)) if not v]
    if missing:
        if os.environ.get("LLM_PROVIDER"):
            raise RuntimeError(f"Knowledge base search {prefix}: set {', '.join(missing)} to search it")
        print(f"(offline mock) Knowledge base search {query[:60]!r}: {', '.join(missing)} not set: empty result", file=sys.stderr)
        return []
    url = f"{base.rstrip('/')}/api/knowledge-bases/{kid}/search"
    try:
        r = httpx.post(url, json={"query": query, "top_k": top_k}, headers={"Authorization": f"Bearer {token}"}, timeout=30,
                       follow_redirects=False)
        body = r.json()
    except (httpx.HTTPError, ValueError) as error:
        raise RuntimeError(f"Knowledge base search {prefix}: no answer from {base} ({type(error).__name__})") from None
    if not (isinstance(body, dict) and body.get("success")):
        error = (body.get("error") if isinstance(body, dict) else None) or {}
        raise RuntimeError(f"Knowledge base search {prefix}: {error.get('code') or 'HTTP ' + str(r.status_code)} {str(error.get('message') or '')[:200]}".rstrip())
    return body.get("data") or []
''',
    "managed_operation": '''

def managed_operation(tool: str, arguments: dict) -> Any:
    """Placeholder for a Superstep managed connection. No external action is performed.
    TODO: implement this tool with your own credentials, operation tracking,
    idempotency and reconciliation before running the exported workflow.
    Studio connection settings and secrets are deliberately not exported."""
    raise NotImplementedError("Managed connection placeholder: implement the tool before running it")
''',
    "call_mcp_tool": '''

def call_mcp_tool(prefix: str, tool: str, arguments: dict) -> Any:
    """MCP nodes call a tool on an MCP server, as Superstep does: one short Streamable HTTP session (initialize,
    tools/call). Each server is configured only by environment variables (never by this file), with its prefix
    MCP_SERVER_<n> (see MCP servers above): <PREFIX>_URL, the server's Streamable HTTP address, and optionally <PREFIX>_HEADERS, a JSON object of headers such
    as {"Authorization": "Bearer ..."}. The URL is your own configuration: it is called as given, without redirects.
    Not configured: None in offline mock mode (LLM_PROVIDER unset), an error when LLM_PROVIDER is set."""
    url = os.environ.get(f"{prefix}_URL")
    if not url:
        if os.environ.get("LLM_PROVIDER"):
            raise RuntimeError(f"MCP tool {tool!r}: set {prefix}_URL to the server's Streamable HTTP address to call it")
        print(f"(offline mock) MCP tool {tool!r}: {prefix}_URL is not set: empty result", file=sys.stderr)
        return None
    try:
        extra = json.loads(os.environ.get(f"{prefix}_HEADERS") or "{}")
    except ValueError:
        raise RuntimeError(f"{prefix}_HEADERS must be a JSON object") from None
    if not isinstance(extra, dict):
        raise RuntimeError(f"{prefix}_HEADERS must be a JSON object")
    session: Optional[str] = None
    with httpx.Client(timeout=30, follow_redirects=False) as client:
        def rpc(message: dict) -> Optional[dict]:
            nonlocal session
            headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                       "MCP-Protocol-Version": MCP_PROTOCOL, **{str(k): str(v) for k, v in extra.items()},
                       **({"Mcp-Session-Id": session} if session else {})}
            try:
                r = client.post(url, content=json.dumps(message), headers=headers)
            except httpx.HTTPError as error:
                raise RuntimeError(f"MCP server {prefix}: connection failed ({type(error).__name__})") from None
            if r.status_code >= 400:
                raise RuntimeError(f"MCP server {prefix}: HTTP {r.status_code}")
            session = r.headers.get("mcp-session-id") or session
            if "id" not in message or r.status_code == 202:
                return None
            if "text/event-stream" in r.headers.get("content-type", ""):
                found = [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:") and line[5:].strip()]
            else:
                found = [r.json()] if r.content else []
            reply = next((m for m in found if isinstance(m, dict) and m.get("id") == message["id"]), None)
            if reply is None:
                raise RuntimeError(f"MCP server {prefix}: no response to {message['method']}")
            if "error" in reply:
                raise RuntimeError(f"MCP server {prefix}: {message['method']}: {str((reply['error'] or {}).get('message') or reply['error'])[:300]}")
            return reply.get("result") or {}

        try:
            rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": MCP_PROTOCOL, "capabilities": {}, "clientInfo": {"name": "superstep-export", "version": "1.0"}}})
            rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})
            result = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}) or {}
        finally:
            if session:
                try:
                    client.delete(url, headers={**{str(k): str(v) for k, v in extra.items()}, "Mcp-Session-Id": session})
                except httpx.HTTPError:
                    pass
    texts = [c.get("text", "") for c in result.get("content") or [] if isinstance(c, dict) and c.get("type") == "text"]
    if result.get("isError"):
        raise RuntimeError(f"MCP tool {tool!r} failed: {(chr(10).join(texts) or 'the tool reported an error')[:500]}")
    if result.get("structuredContent") is not None:
        return result["structuredContent"]
    if texts and len(texts) == len(result.get("content") or []):
        joined = "\\n".join(texts)
        try:
            return json.loads(joined)
        except ValueError:
            return joined
    return result.get("content") or []
''',
    "send_email": '''

def addresses(value: Any) -> list:
    items = value if isinstance(value, list) else [value]
    return [p.strip() for x in items if x not in (None, "") for p in re.split(r"[,;\\n]", str(x)) if p.strip()]


EMAIL_RE = re.compile(r"^[^@\\s<>,;\\"]+@[^@\\s<>,;\\"]+\\.[^@\\s<>,;\\"]+$")
EMAIL_RUN_ID = os.environ.get("SUPERSTEP_RUN_ID") or os.urandom(8).hex()


class PinnedSMTP(smtplib.SMTP):
    """Connects to the checked address; the host name stays the name, so STARTTLS verifies the certificate for it."""
    def __init__(self, ip: str, **kw):
        self.ip = ip
        super().__init__(**kw)

    def _get_socket(self, host, port, timeout):
        return socket.create_connection((self.ip, port), timeout, self.source_address)


class PinnedSMTPSSL(smtplib.SMTP_SSL):
    def __init__(self, ip: str, **kw):
        self.ip = ip
        super().__init__(**kw)

    def _get_socket(self, host, port, timeout):
        return self.context.wrap_socket(socket.create_connection((self.ip, port), timeout, self.source_address), server_hostname=host)


def send_email(message: dict) -> dict:
    """Send email nodes, as in the studio: a node with an SMTP credential in Superstep sends; one without makes a dry
    run (prints the message, returns what would have been sent). Sending uses environment variables only (never this
    file): SMTP_HOST, SMTP_FROM, and optionally SMTP_PORT (587, or 465 with ssl), SMTP_SECURITY (starttls, the
    default and required; ssl; or none), SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM_NAME. As in the studio the host is
    resolved once, private addresses are refused unless STUDIO_SMTP_ALLOW_PRIVATE=1, and the connection goes to the
    checked address. Not configured: a dry run in offline mock mode (LLM_PROVIDER unset), an error when it is set."""
    rcpt = list(dict.fromkeys(message["to"] + message["cc"] + message["bcc"]))
    if not rcpt:
        raise ValueError(f"Send email {message['node']}: no recipient")
    bad = [a for a in rcpt if not EMAIL_RE.match(a)]
    if bad:
        raise ValueError(f"Send email {message['node']}: {bad[0][:100]!r} is not an e-mail address")
    head = {"to": message["to"], "cc": message["cc"], "bcc": message["bcc"], "subject": message["subject"][:998]}
    host, sender = os.environ.get("SMTP_HOST"), os.environ.get("SMTP_FROM")
    if not message["sends"] or not (host and sender):
        missing = ", ".join(n for n, v in (("SMTP_HOST", host), ("SMTP_FROM", sender)) if not v)
        if message["sends"] and os.environ.get("LLM_PROVIDER"):
            raise RuntimeError(f"Send email {message['node']}: set {missing} to send it")
        why = f"{missing} not set" if message["sends"] else "no SMTP credential on this node in the studio"
        print(f"(offline mock) Send email {message['subject'][:60]!r}: dry run, {why}", file=sys.stderr)
        print(f"(e-mail not sent) to {', '.join(message['to'])}: {message['subject']}")
        return {"sent": False, "dry_run": True, **head, "message_id": None, "preview": message["body"][:2000]}
    security = (os.environ.get("SMTP_SECURITY") or "starttls").lower()
    if security not in ("starttls", "ssl", "none"):
        raise ValueError("SMTP_SECURITY must be starttls, ssl or none")
    port = int(os.environ.get("SMTP_PORT") or (465 if security == "ssl" else 587))
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except OSError:
        raise RuntimeError(f"Send email {message['node']}: cannot resolve {host}") from None
    found = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]
    if not found:
        raise RuntimeError(f"Send email {message['node']}: cannot resolve {host}")
    if any(a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified for a in found) \\
            and os.environ.get("STUDIO_SMTP_ALLOW_PRIVATE") != "1":
        raise PermissionError(f"Send email {message['node']}: {host} is a private address; set STUDIO_SMTP_ALLOW_PRIVATE=1 to allow it")
    domain = sender.rsplit("@", 1)[-1]
    key = hashlib.sha256(json.dumps([EMAIL_RUN_ID, message["node"], rcpt, message["subject"], message["body"]]).encode()).hexdigest()[:32]
    mid = f"<{key}@{domain}>"  # the same run and message keep the same Message-ID, so a retried send can be recognised
    msg = EmailMessage()
    name = os.environ.get("SMTP_FROM_NAME")
    msg["From"] = formataddr((name, sender)) if name else sender
    msg["To"] = ", ".join(message["to"])
    if message["cc"]:
        msg["Cc"] = ", ".join(message["cc"])
    msg["Subject"] = " ".join(message["subject"].split())[:998]
    msg["Message-ID"] = mid
    msg.set_content(message["body"])
    ip = str(found[0])
    try:
        if security == "ssl":
            conn = PinnedSMTPSSL(ip, timeout=20, context=ssl.create_default_context())
        else:
            conn = PinnedSMTP(ip, timeout=20)
        conn.connect(host, port)
        if security == "starttls":
            conn.ehlo()
            if not conn.has_extn("starttls"):
                conn.close()
                raise RuntimeError(f"Send email {message['node']}: {host} does not offer STARTTLS (set SMTP_SECURITY=none to send without TLS)")
            conn.starttls(context=ssl.create_default_context())
            conn.ehlo()
        if os.environ.get("SMTP_USERNAME"):
            conn.login(os.environ["SMTP_USERNAME"], os.environ.get("SMTP_PASSWORD") or "")
        try:
            refused = conn.send_message(msg, from_addr=sender, to_addrs=rcpt)
        finally:
            try:
                conn.quit()
            except (OSError, smtplib.SMTPException):
                pass
    except (OSError, smtplib.SMTPException) as error:
        raise RuntimeError(f"Send email {message['node']}: {type(error).__name__}: {str(error)[:200]}") from None
    return {"sent": True, "dry_run": False, **head, "message_id": mid, "refused": sorted(refused)}
''',
}

REDUCER_CODE = {
    "append": '''

def append_items(current: Any, new: Any) -> list:
    """Reducer "append": a list that collects every value written to it, from parallel branches too."""
    current = [] if current is None else (current if isinstance(current, list) else [current])
    return current + (new if isinstance(new, list) else [] if new is None else [new])
''',
    "merge": '''

def merge_objects(current: Any, new: Any) -> dict:
    """Reducer "merge": a shallow merge of objects; later keys win."""
    return {**(current if isinstance(current, dict) else {}), **(new if isinstance(new, dict) else {})}
''',
    "add": '''

def add_numbers(current: Any, new: Any) -> float:
    """Reducer "add": the sum of every number written to it."""
    num = lambda x: x if isinstance(x, (int, float)) and not isinstance(x, bool) else 0  # noqa: E731
    return num(current) + num(new)
''',
}
