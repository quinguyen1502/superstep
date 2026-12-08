"""Core standalone Python browser runtime helpers."""

PY_RUNTIME_CORE = r'''
import atexit
import importlib
import ipaddress
import json
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlsplit

_MUTATING = {"click", "fill", "upload", "download", "evaluate"}
_OBSERVED = {"click", "fill", "extract", "upload", "download", "evaluate"}
_sessions = {}
_guard = threading.Lock()


class BrowserError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class SessionLost(BrowserError):
    def __init__(self, message="session lost"):
        super().__init__("session_lost", message)


class UnknownEffect(BrowserError):
    def __init__(self, message="unknown effect"):
        super().__init__("unknown_effect", message)


class _Page:
    def __init__(self):
        self.url = ""
        self.html = ""
        self.generation = 0
        self.observation = None
        self.elements = []
        self.values = {}


class _Session:
    def __init__(self):
        self.lock = threading.Lock()
        self.seq = 0
        self.active = 0
        self.peak = 0
        self.page = _Page()
        now = time.monotonic()
        self.touched = now
        self.started = now
        self.actions = 0
        self.manager = None
        self.browser = None
        self.context = None
        self.live = None
        self.nav_error = None
        self.documents = 0


class _DenyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise BrowserError("whitelist_denied", "redirect is not followed")


def _env(name):
    if not isinstance(name, str) or not name:
        return ""
    return os.environ.get(name) or ""


def _driver():
    return (os.environ.get("SUPERSTEP_BROWSER_DRIVER") or "memory").strip().lower()


def _fault():
    # One-shot: a lost or unknown outcome is not retried by reading the same variable again.
    value = os.environ.get("SUPERSTEP_BROWSER_FAULT") or ""
    if value:
        os.environ.pop("SUPERSTEP_BROWSER_FAULT", None)
    return value.strip().lower()


def _approved(answer):
    if answer is True:
        return True
    return isinstance(answer, dict) and answer.get("approved") is True


def _public_args(arguments):
    if not isinstance(arguments, dict):
        return {}
    out = {}
    for key, value in arguments.items():
        if key in ("value", "script", "expression", "source_id"):
            out[key] = "[redacted]"
        elif key == "url" and isinstance(value, str):
            parts = urlsplit(value)
            out[key] = f"{parts.scheme}://{parts.hostname or ''}"
        else:
            out[key] = value
    return out


def browser_interrupt(alias, tool, arguments):
    # Lazy import so a memory-driver test can rebind browser_decide and stay offline.
    from langgraph.types import interrupt
    answer = interrupt({"browser": alias, "tool": tool, "arguments": _public_args(arguments)})
    return _approved(answer)


def browser_decide(alias, tool, arguments):
    return browser_interrupt(alias, tool, arguments)


def bind_browser_url(binding, arguments, state):
    if not isinstance(arguments, dict):
        arguments = {}
    source = (binding or {}).get("source") or "model"
    if source == "model":
        return arguments
    if "url" in arguments:
        raise BrowserError("override", "A bound URL cannot be overridden by model arguments")
    if source == "fixed":
        value = (binding or {}).get("value") or ""
    elif source == "state":
        value = render(str((binding or {}).get("value") or ""), state)
    else:
        return arguments
    if not isinstance(value, str) or not value.strip():
        raise BrowserError("missing_url", "Bound URL is missing")
    return {**arguments, "url": value}


def _select(target, state):
    field = (target or {}).get("observation_field") or ""
    result = state.get(field) if isinstance(state, dict) else None
    if not isinstance(result, dict) or result.get("status") != "confirmed":
        raise BrowserError("missing_target", "Browser recipe target is missing or ambiguous")
    observation = result.get("observation") or {}
    elements = observation.get("elements") or []
    role, text = target.get("role"), target.get("text")
    matches = [item for item in elements if item.get("role") == role and (text is None or item.get("text") == text)]
    if len(matches) != 1 or not observation.get("observation_id"):
        raise BrowserError("missing_target", "Browser recipe target is missing or ambiguous")
    return observation["observation_id"], matches[0]["element_id"]


def browser_prepare(tool, arguments, target, targets, state):
    arguments = dict(arguments or {})
    if tool in ("click", "fill") and isinstance(target, dict):
        observation, element = _select(target, state)
        arguments["observation_id"] = observation
        arguments["element_id"] = element
    elif tool == "extract" and isinstance(targets, dict):
        fields, observation = {}, None
        for name, item in targets.items():
            current, element = _select(item, state)
            if observation is not None and observation != current:
                raise BrowserError("stale_observation", "Browser recipe observation changed")
            observation, fields[name] = current, element
        arguments["observation_id"] = observation
        arguments["fields"] = fields
    return arguments


def _policy(alias):
    item = BROWSER_POLICY.get(alias) if isinstance(BROWSER_POLICY, dict) else None
    if not isinstance(item, dict):
        raise BrowserError("missing_policy", "No browser policy for this alias")
    return item


def _origin_of(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise BrowserError("whitelist_denied", "URL scheme or userinfo is not allowed")
    if parts.scheme == "javascript":
        raise BrowserError("whitelist_denied", "javascript URLs are not allowed")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    host = parts.hostname.lower().rstrip(".")
    bracket = f"[{host}]" if ":" in host else host
    suffix = "" if (parts.scheme, port) in (("http", 80), ("https", 443)) else f":{port}"
    return f"{parts.scheme}://{bracket}{suffix}"


def _allowed(policy, url):
    origin = _origin_of(url)
    allowed = []
    for item in policy.get("allowed_origins") or []:
        try:
            allowed.append(_origin_of(item))
        except BrowserError:
            continue
    if origin not in allowed:
        raise BrowserError("whitelist_denied", "URL origin is not on the whitelist")
    return origin


def _private_host(host):
    if not host or host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (not ip.is_global) or ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified


def _require_public(url):
    if _private_host(urlsplit(url).hostname or ""):
        raise BrowserError("private_address", "Playwright and Browserless refuse non-global addresses")


def _check_secrets(policy):
    env = policy.get("env") or {}
    if policy.get("provider") == "browserless":
        if not _env(env.get("endpoint")) or not _env(env.get("token")):
            raise BrowserError("token_missing", "Browserless endpoint and token must be set in the environment")
    proxy = policy.get("proxy") or {}
    if proxy.get("mode") == "custom" and proxy.get("auth") == "basic":
        if not _env(env.get("proxy_username")) or not _env(env.get("proxy_password")):
            raise BrowserError("proxy_credentials_missing", "Proxy username and password must be set in the environment")
    if policy.get("profile") and not _env(env.get("profile")):
        raise BrowserError("profile_missing", "profile state is not in the export; set " + str(env.get("profile") or "SUPERSTEP_BROWSER_PROFILE"))


def _attr(attrs, name):
    # Quote characters are chosen at run time. Patterns are normal strings so the exporter can embed them.
    for quote in ('"', "'"):
        pattern = "\\b" + re.escape(name) + "\\s*=\\s*" + quote
        pattern += "([^" + quote + "]*)" + quote
        match = re.search(pattern, attrs or "", re.I)
        if match:
            return match.group(1)
    return ""


def _clean(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def _role(tag, attrs):
    if tag == "a":
        return "link"
    if tag == "button":
        return "button"
    if tag == "input":
        kind = (_attr(attrs, "type") or "text").lower()
        return "button" if kind in ("submit", "button") else "textbox"
    if tag == "textarea":
        return "textbox"
    if tag == "h1":
        return "heading"
    return "paragraph"


def _label(tag, attrs, inner):
    if tag == "input":
        return _attr(attrs, "aria-label") or _attr(attrs, "placeholder") or _attr(attrs, "value") or ""
    return _clean(inner)


def _elements(html):
    specs = (
        ("a", r"<a\b([^>]*)>(.*?)</a>"),
        ("button", r"<button\b([^>]*)>(.*?)</button>"),
        ("input", r"<input\b([^>]*)/?>"),
        ("textarea", r"<textarea\b([^>]*)>(.*?)</textarea>"),
        ("h1", r"<h1\b([^>]*)>(.*?)</h1>"),
        ("p", r"<p\b([^>]*)>(.*?)</p>"),
    )
    found = []
    for tag, pattern in specs:
        for match in re.finditer(pattern, html or "", re.I | re.S):
            attrs = match.group(1) or ""
            inner = match.group(2) if match.lastindex and match.lastindex >= 2 else ""
            role = _attr(attrs, "role") or _role(tag, attrs)
            found.append((match.start(), tag, attrs, role[:80], _label(tag, attrs, inner)[:1000]))
    found.sort(key=lambda item: item[0])
    elements = []
    for index, (pos, tag, attrs, role, text) in enumerate(found, 1):
        raw_id = _attr(attrs, "id")
        element_id = raw_id if re.fullmatch(r"[A-Za-z0-9_.:-]+", raw_id or "") else f"e{index}"
        elements.append({"element_id": element_id, "role": role, "text": text, "tag": tag, "href": _attr(attrs, "href")})
    return elements


def _title(html):
    match = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.I | re.S)
    return _clean(match.group(1)) if match else ""


def _body_text(html):
    match = re.search(r"<body[^>]*>(.*)</body>", html or "", re.I | re.S)
    return _clean(match.group(1) if match else html)


def _observation(page):
    origin = ""
    if page.url:
        try:
            origin = _origin_of(page.url)
        except BrowserError:
            origin = ""
    return {
        "observation_id": page.observation,
        "page_generation": page.generation,
        "origin": origin,
        "text": _body_text(page.html)[:16000],
        "elements": [{"element_id": item["element_id"], "role": item["role"], "text": item["text"]} for item in page.elements],
    }


def _ok(tool, seq, **extra):
    body = {"status": "confirmed", "operation": tool, "sequence": seq}
    body.update(extra)
    return body


def _http_get(url, policy):
    _allowed(policy, url)
    timeout = max(1, int((policy.get("action_timeout_ms") or 30000) / 1000))
    request = urllib.request.Request(url, headers={"User-Agent": "superstep-export-browser"})
    opener = urllib.request.build_opener(_DenyRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.read(200000).decode("utf-8", "replace")
    except BrowserError:
        raise
    except Exception:
        raise BrowserError("fetch_failed", "fetch failed") from None


'''
