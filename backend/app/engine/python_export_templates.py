"""Python export template strings, naming sets, and literal helpers."""
from __future__ import annotations
import builtins, io, json, keyword, re, tokenize
from typing import Any
from .export_common import one_line as _one_line
from .llm import CLASSIFY
from .templating import VAR_RE, _ONE_FILTER

PY_TYPES = {"string": "str", "number": "float", "integer": "int", "boolean": "bool", "object": "dict", "list": "list"}
REDUCERS = {"append": "append_items", "merge": "merge_objects", "add": "add_numbers"}

# names the file defines or imports: node functions never take them
RESERVED = set(dir(builtins)) | set(keyword.kwlist) | set(keyword.softkwlist) | {
    "annotations", "json", "os", "re", "string", "httpx", "Annotated", "Any", "Optional", "TypedDict", "StateGraph",
    "START", "END", "Command", "interrupt", "MemorySaver", "RetryPolicy", "CachePolicy", "InMemoryCache", "State",
    "dataset_call", "dataset_agent", "dataset_operation_id", "dataset_backend", "dataset_database", "dataset_contract",
    "dataset_check_schema", "dataset_check_storage", "dataset_column", "dataset_normalize", "dataset_row_payload",
    "dataset_expression", "dataset_contains", "dataset_filter", "dataset_find", "dataset_write", "dataset_standalone",
    "setup_datasets", "normalize_cell", "filter_operators", "key_digest", "write_fingerprint", "dataset_size",
    "dataset_formulas", "dataset_read_only", "compile_formulas", "evaluate_formulas", "materialize_formulas",
    "operator", "dataclass",
    "sa", "math", "date", "datetime", "timezone", "sha256", "dataset_now", "postgres_insert", "sqlite_insert",
    "uuid", "RunnableConfig", "AppError",
    "VAR_RE", "FILTER_RE", "FILTERS", "render", "render_args", "LLM_PROVIDER", "DECISION_MODEL", "mock_llm",
    "call_llm", "call_llm_fallback", "fails_over", "resolve_model", "offline_service", "http_request", "HTTP_RUN_ID", "state_path", "pick_branch", "decide", "retrieve", "call_mcp_tool", "MCP_PROTOCOL", "managed_operation", "send_email", "addresses", "EMAIL_RE", "EMAIL_RUN_ID", "PinnedSMTP", "PinnedSMTPSSL", "build_graph",
    "select", "review_approval", "wait_approval", "notify_approval", "approval_post", "approval_judge", "EmailMessage", "ManagedUnknown", "managed_http", "managed_dispatch",
    "EXAMPLE_INPUT", "EXAMPLE_ANSWERS", "main", "graph", "builder", "time", "MAX_CALLS_PER_ROUND", "RESULT_CHARS", "STEP_CHARS",
    "JSON_TYPES", "agent_task", "mock_agent", "call_agent", "is_image", "with_files", "files_note", "call_llm_files", "call_agent_files", "check_arguments", "tool_text", "shorten", *REDUCERS.values()}
RESERVED |= {"browser_call", "bind_browser_url", "browser_prepare", "browser_interrupt", "browser_decide",
             "BROWSER_POLICY", "BrowserError", "SessionLost", "UnknownEffect"}
RESERVED |= {"STORAGE_RUN_ID", "STORAGE_ALLOWED_EXTS", "STORAGE_ALLOWED_MIMES", "STORAGE_DEFAULT_MIMES",
             "STORAGE_MAX_WRITE_BYTES", "storage_config", "storage_check_meta", "storage_write_payload",
             "storage_request_json", "storage_list_files", "storage_read_file", "storage_write_file",
             "storage_call", "storage_read_attachment", "storage_agent", "quote", "unicodedata"}


RULE = re.compile(r"# --- (.+?) -+")
WIDTH = 117


def _rule(title: str) -> str:
    """A section heading comment as wide as the code."""
    return f"# --- {title} ".ljust(WIDTH, "-")


def _doc(text: Any) -> str:
    """Text safe inside a docstring or a comment."""
    return _one_line(text).replace("\\", "\\\\").replace('"""', "'''")


def lit(v: Any, indent: str = "") -> str:
    """A Python literal for `v` in double quotes; multi-line text as a triple-quoted string when that keeps it exact.
    Objects and lists that do not fit on one line get one item per line."""
    if isinstance(v, str):
        if ("\n" in v and '"""' not in v and "\\" not in v and not v.endswith('"')
                and all(c.isprintable() or c == "\n" for c in v)):
            return '"""' + v + '"""'
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool) or v is None or isinstance(v, (int, float)): return repr(v)
    if isinstance(v, dict):
        items = [f"{lit(str(k))}: {lit(x, indent + '    ')}" for k, x in v.items()]
        one = "{" + ", ".join(items) + "}"
        if len(one) + len(indent) <= 100 and "\n" not in one: return one
        return "{\n" + "".join(f"{indent}    {i},\n" for i in items) + indent + "}"
    if isinstance(v, (list, tuple)):
        items = [lit(x, indent + "    ") for x in v]
        one = "[" + ", ".join(items) + "]"
        if len(one) + len(indent) <= 100 and "\n" not in one: return one
        return "[\n" + "".join(f"{indent}    {i},\n" for i in items) + indent + "]"
    return lit(str(v), indent)


def _indent_code(source: str, pad: str = "    ") -> List[str]:
    """`source` indented by `pad`, except the inner lines of multi-line strings (their text must not change)."""
    lines = source.rstrip("\n").split("\n")
    inside: set = set()
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.STRING and tok.end[0] > tok.start[0]:
                inside.update(range(tok.start[0] + 1, tok.end[0] + 1))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return [ln if i in inside or not ln.strip() else pad + ln for i, ln in enumerate(lines, 1)]



TEMPLATES = '''
# --- Templates -----------------------------------------------------------------------------------------------
# Prompts use {{ state.field }} references, as on the canvas. render() fills them in from the state: a path walks
# into objects and lists ({{ state.order.items.0 }}) and filters change the value ({{ state.name | upper }}).

VAR_RE = re.compile(r"%(var)s")
FILTER_RE = re.compile(r"%(filter)s")


def _text(value: Any) -> str:
    return "" if value is None else value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _truncate(value: Any, n: int) -> str:
    s = _text(value)
    return s if len(s) <= n else s[:max(n - 1, 0)] + "…"


FILTERS = {
    "upper": lambda v, _: _text(v).upper(),
    "lower": lambda v, _: _text(v).lower(),
    "trim": lambda v, _: _text(v).strip(),
    "json": lambda v, _: json.dumps(v, ensure_ascii=False),
    "length": lambda v, _: len(v) if isinstance(v, (str, list, dict)) else 0,
    "first": lambda v, _: v[0] if isinstance(v, (str, list)) and v else None,
    "last": lambda v, _: v[-1] if isinstance(v, (str, list)) and v else None,
    "default": lambda v, a: a if v is None or v == "" else v,
    "join": lambda v, a: a.join(_text(x) for x in v) if isinstance(v, list) else _text(v),
    "truncate": _truncate,
}


def _value(match: re.Match, state: dict) -> Any:
    value = state.get(match.group(1))
    for key in [p for p in match.group(2).split(".") if p]:
        if isinstance(value, dict):
            value = value.get(key)
        elif isinstance(value, list) and key.isdigit() and int(key) < len(value):
            value = value[int(key)]
        else:
            value = None
            break
    for f in FILTER_RE.finditer(match.group(3) or ""):
        raw = f.group(2)
        arg = None if raw is None else raw[1:-1] if raw[0] in "\\"'" else int(raw)
        value = FILTERS[f.group(1)](value, arg)
    return value


def render(template: str, state: dict) -> str:
    """The template with each {{ state.x }} replaced by its value."""
    return VAR_RE.sub(lambda m: _text(_value(m, state)), template or "")


def render_args(args: Any, state: dict) -> Any:
    """render() inside objects and lists; a string that is exactly one reference keeps the value's type."""
    if isinstance(args, dict):
        return {k: render_args(v, state) for k, v in args.items()}
    if isinstance(args, list):
        return [render_args(v, state) for v in args]
    if isinstance(args, str):
        m = VAR_RE.fullmatch(args.strip())
        return _value(m, state) if m else render(args, state)
    return args
''' % {"var": VAR_RE.pattern, "filter": _ONE_FILTER.pattern}
assert all(re.fullmatch(r'(?:[^"\\]|\\.)*', p) for p in (VAR_RE.pattern, _ONE_FILTER.pattern))  # fits in r"..."

MODEL = '''
# --- Model ---------------------------------------------------------------------------------------------------
# LLM nodes call call_llm(). Without configuration it is an offline mock: the file runs anywhere, for free, with the
# same answers every time (the studio's mock model). To call a real model, install LangChain and a provider package,
# then name the provider (any provider init_chat_model knows) and set its API key:
#     pip install langchain langchain-openai
#     export LLM_PROVIDER=openai OPENAI_API_KEY=sk-...
LLM_PROVIDER = os.environ.get("LLM_PROVIDER")


def mock_llm(prompt: str, model: str) -> str:
    """Offline answers: a category for classification prompts, else the last line of the prompt echoed back."""
    p = prompt.lower()
    if any(k in p for k in __CLASSIFY_MARKERS__):
        msg = p.split("message:")[-1] if "message:" in p else p
        if any(k in msg for k in __CLASSIFY_ORDER__):
            return "order_status"
        if any(k in msg for k in __CLASSIFY_REFUND__):
            return "refund"
        return "general"
    tail = prompt.strip().splitlines()[-1] if prompt.strip() else ""
    return f"[mock:{model}] Answer: {tail[:200]}"


def resolve_model(provider, slot=None):
    """(provider, init_chat_model kwargs). A set LLM_CRED_<n>_PROVIDER wins, even when LLM_PROVIDER is unset.
    No provider means the offline mock. The credential id is never read here: only the slot name."""
    if slot:
        named = os.environ.get(slot + "_PROVIDER")
        if named:
            key = os.environ.get(slot + "_API_KEY")
            if not key:
                raise RuntimeError("LLM credential " + slot + ": set " + slot + "_API_KEY")
            kwargs = {"api_key": key}
            base = os.environ.get(slot + "_BASE_URL")
            if base:
                kwargs["base_url"] = base
            return named, kwargs
    if not LLM_PROVIDER:
        return None, {}
    return provider or LLM_PROVIDER, {}


def call_llm(prompt: str, model: str, provider: Optional[str] = None, slot: Optional[str] = None) -> str:
    chosen, kwargs = resolve_model(provider, slot)
    if chosen is None:
        return mock_llm(prompt, model)
    from langchain.chat_models import init_chat_model

    reply = init_chat_model(model, model_provider=chosen, **kwargs).invoke(prompt)
    if isinstance(reply.content, str):
        return reply.content
    return "".join(b.get("text", "") for b in reply.content if isinstance(b, dict))
'''
for _part, _words in CLASSIFY.items():  # the studio mock's classification words (app/locales)
    MODEL = MODEL.replace(f"__CLASSIFY_{_part.upper()}__", json.dumps(_words, ensure_ascii=False))


FALLBACK = '''

# --- Model fallback ------------------------------------------------------------------------------------------
# An LLM node with a fallback model, as in the studio: the primary model first; only when it is unreachable, answers
# badly (HTTP 5xx) or is not found (HTTP 404) the fallback model, once. Other errors (a bad key, a refused request)
# stop the node. The fallback uses LLM_FALLBACK_PROVIDER, or LLM_PROVIDER; its key comes from the environment too.
# Offline (no LLM_PROVIDER and no slot provider) only the primary mock answers, as in a studio dry run.
# A set slot provider is used even when LLM_PROVIDER is unset; an unset slot keeps LLM_PROVIDER.
def fails_over(error: Exception) -> bool:
    status = getattr(error, "status_code", None)
    if not isinstance(status, int): status = getattr(getattr(error, "response", None), "status_code", None)
    if isinstance(status, int): return status == 404 or status >= 500
    return isinstance(error, (ConnectionError, TimeoutError)) or type(error).__name__ in (
        "APIConnectionError", "APITimeoutError", "ConnectError", "ConnectTimeout", "ReadTimeout")


def call_llm_fallback(prompt: str, model: str, fallback: str, slot=None, fallback_slot=None) -> str:
    if resolve_model(None, slot)[0] is None:
        return call_llm(prompt, model, slot=slot)
    try:
        return call_llm(prompt, model, slot=slot)
    except Exception as error:
        if not fails_over(error): raise
        print(f"(model fallback) {model} failed ({type(error).__name__}); trying {fallback}", file=sys.stderr)
    return call_llm(prompt, fallback, os.environ.get("LLM_FALLBACK_PROVIDER") or LLM_PROVIDER, slot=fallback_slot)
'''

FALLBACK_FILES = '''


def call_llm_files_fallback(prompt: str, model: str, fallback: str, files: Any, slot=None, fallback_slot=None) -> str:
    """call_llm_fallback() for a message with files: the fallback model gets the same prompt and files, once."""
    if resolve_model(None, slot)[0] is None:
        return call_llm_files(prompt, model, files, slot=slot)
    try:
        return call_llm_files(prompt, model, files, slot=slot)
    except Exception as error:
        if not fails_over(error): raise
        print(f"(model fallback) {model} failed ({type(error).__name__}); trying {fallback}", file=sys.stderr)
    return call_llm_files(prompt, fallback, files, os.environ.get("LLM_FALLBACK_PROVIDER") or LLM_PROVIDER, fallback_slot)
'''

FILES = '''
# --- Attachments ---------------------------------------------------------------------------------------------
# Files a chat sent with the message, for nodes with "Include attachments": a list of {name, type, text?, text_cut?,
# data_url?}. A document reaches the model as text after the prompt. An image reaches it only when its record carries
# a data_url ("data:image/png;base64,...") that you supply; otherwise the model gets a note.


def is_image(f: dict) -> bool:
    return str(f.get("type") or "").startswith("image/")


def with_files(prompt: str, files: Any) -> tuple:
    """(text, image parts) of one user message with its files."""
    text, images = [prompt], []
    for f in files if isinstance(files, list) else []:
        if not isinstance(f, dict):
            continue
        name = f.get("name")
        if is_image(f):
            url = f.get("data_url")
            if isinstance(url, str) and url.startswith("data:"):
                images.append({"type": "image_url", "image_url": {"url": url}})
            else:
                text.append(f"An image named {name} was attached, but no image data was given.")
        else:
            body, cut = f.get("text") or "", " (cut)" if f.get("text_cut") else ""
            text.append(f'Attached document "{name}"{cut}:\\n{body}' if body else f'Attached document "{name}" has no text.')
    return "\\n\\n".join(t for t in text if t), images


def files_note(files: Any) -> str:
    """What the offline mock says it received: each file's kind and name."""
    return "Attachments: " + ", ".join(f"{'image' if is_image(f) else 'document'} {f.get('name')}" for f in files if isinstance(f, dict))


def call_llm_files(prompt: str, model: str, files: Any, provider: Optional[str] = None, slot: Optional[str] = None) -> str:
    """call_llm() with the files sent with the message."""
    files = files if isinstance(files, list) else []
    chosen, kwargs = resolve_model(provider, slot)
    if chosen is None:
        return mock_llm(prompt, model) + (f"\\n{files_note(files)}" if files else "")
    from langchain.chat_models import init_chat_model
    from langchain_core.messages import HumanMessage

    text, images = with_files(prompt, files)
    reply = init_chat_model(model, model_provider=chosen, **kwargs).invoke([HumanMessage([{"type": "text", "text": text}] + images)] if images else text)
    if isinstance(reply.content, str):
        return reply.content
    return "".join(b.get("text", "") for b in reply.content if isinstance(b, dict))
'''

ROUTING = '''
# --- Routing -------------------------------------------------------------------------------------------------


def state_path(state: dict, path: str) -> Any:
    """Walk `field[.key|.0]...` inside `state`; missing keys or out-of-range indices give None."""
    parts = [p for p in str(path or "").split(".") if p]
    if not parts:
        return None
    cur: Any = state.get(parts[0])
    for key in parts[1:]:
        if isinstance(cur, dict):
            cur = cur.get(key)
        elif isinstance(cur, list) and key.isdigit() and int(key) < len(cur):
            cur = cur[int(key)]
        else:
            return None
    return cur


def pick_branch(value: str, labels: list) -> Optional[str]:
    """The label `value` names: an exact match, then a match ignoring case, spaces and punctuation, then the longest
    label found in it as a whole word. None when no label (or two equally long ones) matches."""
    if value in labels:
        return value
    norm = lambda x: x.strip().strip(string.punctuation + " ").casefold()  # noqa: E731
    for label in labels:
        if norm(label) and norm(label) == norm(value):
            return label
    hits = [k for k in labels if norm(k) and re.search(rf"(?<!\\w){re.escape(norm(k))}(?!\\w)", value.casefold())]
    if not hits:
        return None
    best = max(len(norm(k)) for k in hits)
    top = [k for k in hits if len(norm(k)) == best]
    return top[0] if len(top) == 1 else None
'''

DECIDE = '''
# --- Decisions -----------------------------------------------------------------------------------------------
# In Superstep a Decision node asks TypeSafe's Jev model typed questions. Here the mock answers offline (the first
# option named in the text, the lowest score, 0.5 for yes/no); with LLM_PROVIDER set, call_llm() answers instead.
DECISION_MODEL = os.environ.get("DECISION_MODEL", "gpt-4o-mini")


def decide(text: str, question: dict, slot=None) -> Any:
    """The answer to one question: an option label ("choice"), a level index ("score") or 0 to 1 ("noul")."""
    kind, instructions = question["type"], question["instructions"]
    offline = resolve_model(None, slot)[0] is None
    if kind == "choice":
        labels = question["options"]
        if offline:
            low = text.casefold()
            return next((x for x in labels if re.search(rf"(?<!\\w){re.escape(x.casefold())}(?!\\w)", low)), labels[0])
        reply = call_llm(f"{instructions}\\n\\nText:\\n{text}\\n\\nAnswer with one of: {', '.join(labels)}", DECISION_MODEL, slot=slot)
        return pick_branch(reply.strip(), labels) or labels[0]
    if offline:
        return 0.0 if kind == "score" else 0.5
    if kind == "score":
        levels = "\\n".join(f"{i}: {level}" for i, level in enumerate(question["levels"]))
        reply = call_llm(f"{instructions}\\n\\nText:\\n{text}\\n\\nLevels:\\n{levels}\\n\\nAnswer with the level number.", DECISION_MODEL, slot=slot)
    else:
        reply = call_llm(f"{instructions}\\n\\nText:\\n{text}\\n\\nHow likely is it true, from 0 to 1? Answer with a number.", DECISION_MODEL, slot=slot)
    found = re.search(r"\\d+(?:\\.\\d+)?", reply)
    return float(found.group()) if found else 0.0
'''
