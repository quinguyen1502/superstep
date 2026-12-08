"""Generated Python managed-connection runtime helpers."""

PY_MANAGED = r'''
# --- Managed connections ---------------------------------------------------------------------------------
# Settings and secrets are JSON environment variables MANAGED_<n>_SETTINGS and MANAGED_<n>_SECRETS. The adapter
# name is written; the Studio server id and the secret values are not. Targets are resolved once and pinned
# (STUDIO_MCP_ALLOW_PRIVATE=1 allows a private address). Redirects are never followed. TELEGRAM_API_URL,
# SLACK_API_URL and WHATSAPP_API_URL override those APIs. The Google token URL is always
# https://oauth2.googleapis.com/token. SUPERSTEP_MANAGED_STATE (default .superstep-managed-state.json) remembers
# an outcome: the same key and arguments return it, different arguments conflict, and an unknown outcome is not
# retried. Not configured: a dry run when LLM_PROVIDER is unset, an error naming the variables when it is set.

class ManagedUnknown(Exception):
    """The remote call did not say whether it happened. It is not sent again."""


def managed_operation(tool, arguments, prefix=None, adapter=None):
    """Run one managed tool, or raise when this step has no adapter prefix.

    TODO: implement this tool with your own credentials, operation tracking,
    idempotency and reconciliation before running the exported workflow.
    Studio connection settings and secrets are deliberately not exported.
    A call without a prefix is a Managed connection placeholder.
    """
    if not isinstance(prefix, str) or not prefix or not isinstance(adapter, str) or not adapter:
        raise NotImplementedError("Managed connection placeholder: implement the tool before running it")
    if not isinstance(arguments, dict):
        raise RuntimeError(f"Managed connection {prefix}: arguments must be an object")
    settings_raw, secrets_raw = os.environ.get(prefix + "_SETTINGS"), os.environ.get(prefix + "_SECRETS")
    if not settings_raw or not secrets_raw:
        missing = [name for name, value in ((prefix + "_SETTINGS", settings_raw), (prefix + "_SECRETS", secrets_raw)) if not value]
        if os.environ.get("LLM_PROVIDER"):
            raise RuntimeError(f"Managed connection {prefix}: set {', '.join(missing)}")
        print(f"(offline mock) Managed connection {adapter} {tool!r}: {', '.join(missing)} not set: dry run", file=sys.stderr)
        return {"outcome": "dry_run", "tool": tool}
    try:
        settings, secrets = json.loads(settings_raw), json.loads(secrets_raw)
    except ValueError:
        raise RuntimeError(f"Managed connection {prefix}: SETTINGS and SECRETS must be JSON objects") from None
    if not isinstance(settings, dict) or not isinstance(secrets, dict):
        raise RuntimeError(f"Managed connection {prefix}: SETTINGS and SECRETS must be JSON objects")
    state = managed_load()
    if state is None or not managed_save(state):
        raise RuntimeError(f"Managed connection {prefix}: cannot write {managed_state_path()}")
    key = managed_key(prefix, tool)
    fingerprint = hashlib.sha256(json.dumps(arguments, sort_keys=True, default=str).encode()).hexdigest()
    row = state.get(key)
    if isinstance(row, dict):
        if row.get("fingerprint") != fingerprint:
            raise RuntimeError(f"Managed connection {prefix}: {tool} conflicts with a stored operation")
        if row.get("outcome") == "unknown":
            raise RuntimeError(f"Managed connection {prefix}: {tool} outcome is unknown and is not retried")
        return row.get("result")
    try:
        result = managed_dispatch(adapter, tool, settings, secrets, arguments, key)
    except ManagedUnknown:
        state[key] = {"fingerprint": fingerprint, "outcome": "unknown"}
        managed_save(state)
        raise RuntimeError(f"Managed connection {prefix}: {tool} outcome is unknown and is not retried") from None
    state[key] = {"fingerprint": fingerprint, "outcome": result.get("outcome") or "confirmed", "result": result}
    if not managed_save(state):
        raise RuntimeError(f"Managed connection {prefix}: cannot write {managed_state_path()}")
    return result


def managed_state_path():
    return os.environ.get("SUPERSTEP_MANAGED_STATE") or ".superstep-managed-state.json"


def managed_load():
    try:
        with open(managed_state_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None


def managed_save(data):
    path = managed_state_path()
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.replace(path + ".tmp", path)
        return True
    except OSError:
        return False


def managed_key(prefix, tool):
    base = os.environ.get("SUPERSTEP_RUN_ID") or "local"
    return hashlib.sha256(json.dumps([base, prefix, tool]).encode()).hexdigest()[:32]


def managed_blocked(address):
    return address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_multicast or address.is_unspecified


def managed_http(method, url, headers=None, json_body=None, form=None, raw=None, max_bytes=262144):
    """One pinned request. Redirects are not followed. A network error is an unknown outcome."""
    target = httpx.URL(url)
    if target.scheme not in ("http", "https") or not target.host:
        raise RuntimeError("Managed connection: only http(s) URLs can be called")
    port = target.port or (443 if target.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(target.host, port, proto=socket.IPPROTO_TCP)
    except OSError:
        raise RuntimeError(f"Managed connection: cannot resolve {target.host}") from None
    addresses = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]
    if not addresses:
        raise RuntimeError(f"Managed connection: cannot resolve {target.host}")
    if any(managed_blocked(item) for item in addresses) and os.environ.get("STUDIO_MCP_ALLOW_PRIVATE") != "1":
        raise PermissionError(f"Managed connection: {target.host} is a private address; set STUDIO_MCP_ALLOW_PRIVATE=1 to allow it")
    host = target.netloc.decode("ascii") if isinstance(target.netloc, bytes) else str(target.netloc)
    pinned = target.copy_with(host=str(addresses[0]), username=None, password=None)
    hdrs = {"Host": host, **(headers or {})}
    extensions = {"sni_hostname": target.host} if target.scheme == "https" else {}
    payload = {}
    if raw is not None:
        payload["content"] = raw if isinstance(raw, bytes) else str(raw).encode()
    elif form is not None:
        payload["data"] = form
    elif json_body is not None:
        payload["json"] = json_body
    try:
        with httpx.Client(timeout=20, follow_redirects=False, trust_env=False) as client:
            request = client.build_request(method, pinned, headers=hdrs, extensions=extensions, **payload)
            response = client.send(request)
            body = response.content
    except httpx.HTTPError:
        raise ManagedUnknown() from None
    if len(body) > max_bytes:
        raise ManagedUnknown()
    return response.status_code, body, response.headers


def managed_json(status, body):
    if status == 408 or status >= 500 or status == 202:
        raise ManagedUnknown()
    if not 200 <= status < 300:
        raise RuntimeError(f"Managed connection: HTTP {status}")
    try:
        return json.loads(body)
    except ValueError:
        raise ManagedUnknown() from None


def managed_dispatch(adapter, tool, settings, secrets, arguments, key):
    fn = {"telegram": managed_telegram, "slack": managed_slack, "whatsapp": managed_whatsapp, "teams": managed_teams,
          "http_api": managed_http_api, "email": managed_email, "google_sheets": managed_sheets,
          "google_drive": managed_drive, "web": managed_web}.get(adapter)
    if fn is None:
        raise RuntimeError(f"Managed connection: unknown adapter {adapter}")
    return fn(tool, settings, secrets, arguments, key)


def managed_telegram(tool, settings, secrets, arguments, key):
    if tool != "send_message":
        raise RuntimeError(f"Managed connection telegram: unknown tool {tool}")
    token, chat = str(secrets.get("bot_token") or ""), str(settings.get("chat_id") or "")
    if not token or not re.fullmatch(r"-?\d{1,20}", chat):
        raise RuntimeError("Managed connection telegram: settings.chat_id and secrets.bot_token are required")
    text = arguments.get("text")
    if not isinstance(text, str) or not text or len(text) > 4000:
        raise RuntimeError("Managed connection telegram: text is required")
    base = (os.environ.get("TELEGRAM_API_URL") or "https://api.telegram.org").rstrip("/")
    payload = {"chat_id": chat, "text": text, "disable_web_page_preview": True}
    if arguments.get("reply_to_message_id"):
        payload["reply_parameters"] = {"message_id": arguments["reply_to_message_id"], "allow_sending_without_reply": True}
    status, body, _ = managed_http("POST", f"{base}/bot{token}/sendMessage", json_body=payload)
    data = managed_json(status, body)
    if not isinstance(data, dict) or data.get("ok") is not True or not isinstance((data.get("result") or {}).get("message_id"), int):
        raise ManagedUnknown()
    return {"outcome": "confirmed", "operation_id": key, "message_id": data["result"]["message_id"]}


def managed_slack(tool, settings, secrets, arguments, key):
    if tool != "send_message":
        raise RuntimeError(f"Managed connection slack: unknown tool {tool}")
    token, channel = str(secrets.get("bot_token") or ""), str(settings.get("destination_channel") or "")
    if not token or not re.fullmatch(r"[CGD][A-Z0-9]{2,20}", channel):
        raise RuntimeError("Managed connection slack: settings.destination_channel and secrets.bot_token are required")
    text = arguments.get("text")
    if not isinstance(text, str) or not text or len(text) > 4000:
        raise RuntimeError("Managed connection slack: text is required")
    base = (os.environ.get("SLACK_API_URL") or "https://slack.com/api").rstrip("/")
    status, body, _ = managed_http("POST", base + "/chat.postMessage", headers={"Authorization": "Bearer " + token},
                                    json_body={"channel": channel, "text": text, "mrkdwn": False, "unfurl_links": False, "unfurl_media": False})
    data = managed_json(status, body)
    if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("ts"), str):
        raise ManagedUnknown()
    return {"outcome": "confirmed", "operation_id": key, "delivery": "accepted", "ts": data["ts"]}


def managed_whatsapp(tool, settings, secrets, arguments, key):
    if tool != "send_message":
        raise RuntimeError(f"Managed connection whatsapp: unknown tool {tool}")
    phone, token, recipient = str(secrets.get("phone_number_id") or ""), str(secrets.get("access_token") or ""), str(settings.get("recipient_phone") or "")
    if not phone or not token or not re.fullmatch(r"[1-9]\d{5,19}", recipient):
        raise RuntimeError("Managed connection whatsapp: recipient, phone_number_id and access_token are required")
    text = arguments.get("text")
    if not isinstance(text, str) or not text:
        raise RuntimeError("Managed connection whatsapp: text is required")
    base = (os.environ.get("WHATSAPP_API_URL") or "https://graph.facebook.com/v21.0").rstrip("/")
    status, body, _ = managed_http("POST", f"{base}/{phone}/messages", headers={"Authorization": "Bearer " + token},
                                    json_body={"messaging_product": "whatsapp", "to": recipient, "type": "text", "text": {"body": text, "preview_url": False}})
    data = managed_json(status, body)
    messages = data.get("messages") if isinstance(data, dict) else None
    mid = messages[0].get("id") if isinstance(messages, list) and len(messages) == 1 and isinstance(messages[0], dict) else None
    if data.get("error") or not isinstance(mid, str):
        raise ManagedUnknown()
    return {"outcome": "confirmed", "operation_id": key, "delivery": "accepted", "message_id": mid}


def managed_teams(tool, settings, secrets, arguments, key):
    if tool != "send_message":
        raise RuntimeError(f"Managed connection teams: unknown tool {tool}")
    url, text = str(secrets.get("webhook_url") or ""), arguments.get("text")
    if not url.startswith("https://") or not isinstance(text, str) or not text:
        raise RuntimeError("Managed connection teams: secrets.webhook_url and text are required")
    status, body, _ = managed_http("POST", url, json_body={"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive",
        "content": {"type": "AdaptiveCard", "version": "1.4", "body": [{"type": "TextBlock", "text": text, "wrap": True}]}}]})
    if status == 408 or status >= 500 or status == 202:
        raise ManagedUnknown()
    if not 200 <= status < 300:
        raise RuntimeError(f"Managed connection teams: HTTP {status}")
    return {"outcome": "confirmed", "operation_id": key, "delivery": "accepted"}


def managed_http_api(tool, settings, secrets, arguments, key):
    try:
        specs = json.loads(settings.get("tools_json") or "[]")
    except ValueError:
        raise RuntimeError("Managed connection http_api: settings.tools_json must be JSON") from None
    spec = next((item for item in specs if isinstance(item, dict) and item.get("name") == tool), None)
    if spec is None:
        raise RuntimeError(f"Managed connection http_api: unknown tool {tool}")
    method = str(spec.get("method") or "GET").upper()
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        raise RuntimeError(f"Managed connection http_api: method {method} is not allowed")
    path = str(spec.get("path") or "/")
    if not path.startswith("/"):
        path = "/" + path
    base = str(settings.get("base_url") or "").rstrip("/")
    extra = secrets.get("headers") if isinstance(secrets.get("headers"), dict) else {}
    headers = {str(name): str(value) for name, value in extra.items()}
    headers["Idempotency-Key"] = key
    status, body, _ = managed_http(method, base + path, headers=headers, json_body=None if method == "GET" else arguments)
    if status == 408 or status >= 500 or status == 202:
        raise ManagedUnknown()
    if not 200 <= status < 300:
        raise RuntimeError(f"Managed connection http_api: HTTP {status}")
    try:
        parsed = json.loads(body) if body else None
    except ValueError:
        parsed = body.decode("utf-8", "replace")[:4000]
    return {"outcome": "confirmed", "operation_id": key, "result": parsed}


def managed_email(tool, settings, secrets, arguments, key):
    if tool != "send_email":
        raise RuntimeError(f"Managed connection email: unknown tool {tool}")
    recipients = [part.strip() for part in re.split(r"[,;\n]", str(settings.get("recipients") or "")) if part.strip()]
    if not recipients or any(not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", item) for item in recipients):
        raise RuntimeError("Managed connection email: settings.recipients must be e-mail addresses")
    host, sender = os.environ.get("SMTP_HOST"), os.environ.get("SMTP_FROM")
    if not host or not sender:
        if os.environ.get("LLM_PROVIDER"):
            raise RuntimeError("Managed connection email: set SMTP_HOST and SMTP_FROM")
        print("(offline mock) Managed connection email: SMTP_HOST not set: dry run", file=sys.stderr)
        return {"outcome": "dry_run", "tool": tool}
    text = arguments.get("text")
    if not isinstance(text, str) or not text:
        raise RuntimeError("Managed connection email: text is required")
    security = (os.environ.get("SMTP_SECURITY") or "starttls").lower()
    if security not in ("starttls", "ssl", "none"):
        raise RuntimeError("SMTP_SECURITY must be starttls, ssl or none")
    port = int(os.environ.get("SMTP_PORT") or (465 if security == "ssl" else 587))
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except OSError:
        raise RuntimeError(f"Managed connection email: cannot resolve {host}") from None
    found = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]
    if not found:
        raise RuntimeError(f"Managed connection email: cannot resolve {host}")
    if any(managed_blocked(item) for item in found) and os.environ.get("STUDIO_SMTP_ALLOW_PRIVATE") != "1":
        raise PermissionError(f"Managed connection email: {host} is a private address; set STUDIO_SMTP_ALLOW_PRIVATE=1 to allow it")
    message = EmailMessage()
    message["From"] = sender
    message["To"] = ", ".join(recipients)
    message["Subject"] = " ".join(str(arguments.get("subject") or "Superstep").split())[:998]
    message["Message-ID"] = f"<{key}@{sender.rsplit('@', 1)[-1]}>"
    message.set_content(text)
    ip = str(found[0])
    try:
        conn = ManagedSMTPSSL(ip, timeout=20, context=ssl.create_default_context()) if security == "ssl" else ManagedSMTP(ip, timeout=20)
        conn.connect(host, port)
        if security == "starttls":
            conn.ehlo()
            if not conn.has_extn("starttls"):
                conn.close()
                raise RuntimeError(f"Managed connection email: {host} does not offer STARTTLS")
            conn.starttls(context=ssl.create_default_context())
            conn.ehlo()
        if os.environ.get("SMTP_USERNAME"):
            conn.login(os.environ["SMTP_USERNAME"], os.environ.get("SMTP_PASSWORD") or "")
        refused = conn.send_message(message, from_addr=sender, to_addrs=recipients)
        try:
            conn.quit()
        except (OSError, smtplib.SMTPException):
            pass
    except (OSError, smtplib.SMTPException) as error:
        raise ManagedUnknown() from error
    if refused:
        raise ManagedUnknown()
    return {"outcome": "confirmed", "operation_id": key, "delivery": "accepted"}


class ManagedSMTP(smtplib.SMTP):
    def __init__(self, ip, **kwargs):
        self.ip = ip
        super().__init__(**kwargs)

    def _get_socket(self, host, port, timeout):
        return socket.create_connection((self.ip, port), timeout, self.source_address)


class ManagedSMTPSSL(smtplib.SMTP_SSL):
    def __init__(self, ip, **kwargs):
        self.ip = ip
        super().__init__(**kwargs)

    def _get_socket(self, host, port, timeout):
        return self.context.wrap_socket(socket.create_connection((self.ip, port), timeout, self.source_address), server_hostname=host)


def managed_google_token(raw, scope):
    try:
        jwt = __import__("jwt")
    except ImportError:
        raise RuntimeError("Managed Google connection: install PyJWT and cryptography") from None
    try:
        account = json.loads(raw)
        now = int(time.time())
        assertion = jwt.encode({"iss": account["client_email"], "scope": scope, "aud": "https://oauth2.googleapis.com/token",
                                 "iat": now, "exp": now + 3600}, account["private_key"], algorithm="RS256")
    except (KeyError, TypeError, ValueError):
        raise RuntimeError("Managed Google connection: the secret is not a service-account JSON") from None
    if isinstance(assertion, bytes):
        assertion = assertion.decode("ascii")
    status, body, _ = managed_http("POST", "https://oauth2.googleapis.com/token",
                                    form={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
    data = managed_json(status, body)
    token = data.get("access_token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token:
        raise ManagedUnknown()
    return token


def managed_sheets(tool, settings, secrets, arguments, key):
    if tool != "append_row":
        raise RuntimeError(f"Managed connection google_sheets: unknown tool {tool}")
    sheet, spreadsheet = str(settings.get("sheet_name") or ""), str(settings.get("spreadsheet_id") or "")
    if not sheet or not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", spreadsheet):
        raise RuntimeError("Managed connection google_sheets: spreadsheet_id and sheet_name are required")
    values = arguments.get("values")
    if not isinstance(values, list) or not values:
        raise RuntimeError("Managed connection google_sheets: values are required")
    token = managed_google_token(str(secrets.get("service_account") or ""), "https://www.googleapis.com/auth/spreadsheets")
    from urllib.parse import quote
    area = "'" + sheet.replace("'", "''") + "'!A:" + chr(ord("A") + len(values))
    url = ("https://sheets.googleapis.com/v4/spreadsheets/" + spreadsheet + "/values/" + quote(area, safe="")
           + ":append?valueInputOption=RAW&insertDataOption=INSERT_ROWS")
    status, body, _ = managed_http("POST", url, headers={"Authorization": "Bearer " + token},
                                    json_body={"majorDimension": "ROWS", "values": [[*values, key]]})
    data = managed_json(status, body)
    updated = (data.get("updates") or {}) if isinstance(data, dict) else {}
    if updated.get("updatedRows") != 1:
        raise ManagedUnknown()
    return {"outcome": "confirmed", "operation_id": key, "updated_range": updated.get("updatedRange")}


def managed_drive(tool, settings, secrets, arguments, key):
    if tool not in ("list_files", "get_file", "read_text_file", "create_text_file"):
        raise RuntimeError(f"Managed connection google_drive: unknown tool {tool}")
    folder = str(settings.get("folder_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", folder):
        raise RuntimeError("Managed connection google_drive: settings.folder_id is required")
    token = managed_google_token(str(secrets.get("google_credentials") or secrets.get("service_account") or ""), "https://www.googleapis.com/auth/drive")
    headers = {"Authorization": "Bearer " + token}
    status, body, _ = managed_http("GET", "https://www.googleapis.com/drive/v3/files/" + folder + "?supportsAllDrives=true&fields=id,mimeType,trashed,driveId", headers=headers)
    meta = managed_json(status, body)
    if not isinstance(meta, dict) or meta.get("mimeType") != "application/vnd.google-apps.folder" or meta.get("trashed") is not False:
        raise RuntimeError("Managed connection google_drive: the folder is not usable")
    if tool == "create_text_file" and not meta.get("driveId"):
        raise RuntimeError("Managed connection google_drive: creating a file needs a Shared Drive folder")
    if tool == "list_files":
        from urllib.parse import quote
        query = quote("'" + folder + "' in parents and trashed = false", safe="")
        status, body, _ = managed_http("GET", "https://www.googleapis.com/drive/v3/files?supportsAllDrives=true&includeItemsFromAllDrives=true&pageSize=100&fields=files(id,name,mimeType)&q=" + query, headers=headers)
        data = managed_json(status, body)
        return {"outcome": "confirmed", "operation_id": key, "files": data.get("files") if isinstance(data, dict) else []}
    if tool == "create_text_file":
        name, content = arguments.get("name"), arguments.get("content")
        if not isinstance(name, str) or not name or not isinstance(content, str):
            raise RuntimeError("Managed connection google_drive: name and content are required")
        status, body, _ = managed_http("POST", "https://www.googleapis.com/drive/v3/files?supportsAllDrives=true", headers=headers,
                                        json_body={"name": name, "parents": [folder], "mimeType": "text/plain", "appProperties": {"studio_operation": key}})
        created = managed_json(status, body)
        file_id = created.get("id") if isinstance(created, dict) else None
        if not isinstance(file_id, str):
            raise ManagedUnknown()
        status, raw, _ = managed_http("PATCH", "https://www.googleapis.com/upload/drive/v3/files/" + file_id + "?uploadType=media&supportsAllDrives=true",
                                       headers={**headers, "Content-Type": "text/plain"}, raw=content)
        if status == 408 or status >= 500 or status == 202:
            raise ManagedUnknown()
        if not 200 <= status < 300:
            raise RuntimeError("Managed connection google_drive: HTTP " + str(status))
        return {"outcome": "confirmed", "operation_id": key, "file_id": file_id, "content_stored": True}
    file_id = str(arguments.get("file_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", file_id):
        raise RuntimeError("Managed connection google_drive: file_id is required")
    if tool == "get_file":
        status, body, _ = managed_http("GET", "https://www.googleapis.com/drive/v3/files/" + file_id + "?supportsAllDrives=true&fields=id,name,mimeType,parents", headers=headers)
        return {"outcome": "confirmed", "operation_id": key, "file": managed_json(status, body)}
    status, body, _ = managed_http("GET", "https://www.googleapis.com/drive/v3/files/" + file_id + "?alt=media&supportsAllDrives=true", headers=headers)
    if status == 408 or status >= 500:
        raise ManagedUnknown()
    if not 200 <= status < 300:
        raise RuntimeError(f"Managed connection google_drive: HTTP {status}")
    return {"outcome": "confirmed", "operation_id": key, "text": body.decode("utf-8", "replace")[:65536]}


def managed_web(tool, settings, secrets, arguments, key):
    if tool not in ("fetch_url", "read_page"):
        raise RuntimeError(f"Managed connection web: unknown tool {tool}")
    url = str(arguments.get("url") or settings.get("url") or "")
    if not url.startswith("https://") and not (url.startswith("http://") and os.environ.get("STUDIO_MCP_ALLOW_PRIVATE") == "1"):
        raise RuntimeError("Managed connection web: url must be https")
    status, body, _ = managed_http("GET", url, headers={"Accept": "text/plain,text/html"}, max_bytes=262144)
    if status == 408 or status >= 500:
        raise ManagedUnknown()
    if not 200 <= status < 300:
        raise RuntimeError(f"Managed connection web: HTTP {status}")
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", body.decode("utf-8", "replace"))
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = " ".join(text.split())
    return {"outcome": "confirmed", "operation_id": key, "text": text[:8000]}
'''
