"""Node executors: build the LangGraph node function for each node type."""
from __future__ import annotations
import asyncio
import ipaddress
import ssl
import threading
import weakref
from typing import Any, Callable, Dict, Optional
from urllib.parse import unquote, urlsplit
import httpx
from ..core import config
from ..core.errors import AppError
from ..core.net import pinned_request, public_address
from . import agents, attachments, code_languages, code_runtime, dataset_nodes, decisions, emails, foreach, llm as _llm_mod, storage_files
from .effects import Effects, call_tool
from .errors import Interrupt
from .llm import LLMError, TokenBuffer, acall_llm, call_llm
from .ports import Ports
from .templating import render, render_args
from .tools import TOOLS
from .usage import UsageSink


Resolver = Callable[[str], Dict[str, Any]]


def token_stream(nid: str) -> Optional[TokenBuffer]:
    """Live LLM text for the run stream: LangGraph `custom` stream mode, None outside a streamed run."""
    try: from langgraph.config import get_stream_writer; write = get_stream_writer()
    except Exception: return None
    return TokenBuffer(lambda delta: write({"node": nid, "delta": delta}))


def code_call(nid: str, d: Dict[str, Any], state: Dict[str, Any], ports: Ports) -> Any:
    """Tool node Code mode: main(state) in the sandbox. What it printed goes to the trace (`code_output`)."""
    if config.code_runtime() == "subprocess" and ports.code_audit is not None and code_runtime.claim_first_unisolated_call():
        try: ports.code_audit()  # first unisolated call since this process started
        except Exception: pass
    language = code_languages.language_of(d)
    args = {}
    if (version_id := d.get("environment_version_id")) is not None:
        args["environment"] = code_runtime.require_environment(ports.code_environment, version_id, language)
    res = code_runtime.run_code(d.get("code") or "", dict(state), node=nid, timeout=d.get("timeout"), cancelled=ports.cancelled,
                                language=language, **args)
    try: from langgraph.config import get_stream_writer; get_stream_writer()({"node": nid, "code_output": res.trace()})
    except Exception: pass  # outside a streamed run
    return res.value


def http_call(nid: str, d: Dict[str, Any], state: Dict[str, Any], extra: Dict[str, str]) -> Any:
    """HTTP Tool request: public http(s) addresses only unless STUDIO_HTTP_TOOL_ALLOW_PRIVATE=1.
    The host is resolved once and the request connects to that checked IP; redirects are never followed."""
    return http_send(nid, d.get("method", "GET"), render(d.get("url", ""), state), render(d.get("body", ""), state), extra)


_ORIG_HTTPX_CLIENT = httpx.Client
_ORIG_HTTPX_ASYNC_CLIENT = httpx.AsyncClient
_HTTP_TOOL_LIMITS = httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=30.0)
_HTTP_POOL_MAX_HOSTS = 64
_ssl_ctx: Optional[ssl.SSLContext] = None
_ssl_lock = threading.Lock()
_pool_lock = threading.Lock()
_sync_http_pools: Dict[str, httpx.Client] = {}
_async_http_pools: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, Dict[str, httpx.AsyncClient]]" = weakref.WeakKeyDictionary()


def _ssl_context() -> ssl.SSLContext:
    """Return a lazily cached default SSLContext so pooled HTTP Tool clients avoid reloading CA certs."""
    global _ssl_ctx
    if _ssl_ctx is None:
        with _ssl_lock:
            if _ssl_ctx is None:
                _ssl_ctx = ssl.create_default_context()
    return _ssl_ctx


def _pooled_http_client(sni: str) -> httpx.Client:
    """Return a pooled sync Client isolated by SNI hostname (plain HTTP shares key '')."""
    with _pool_lock:
        c = _sync_http_pools.get(sni)
        if c is not None and not c.is_closed:
            return c
        if len(_sync_http_pools) >= _HTTP_POOL_MAX_HOSTS:
            old = _sync_http_pools.pop(next(iter(_sync_http_pools)))
            try:
                old.close()
            except Exception:
                pass
        c = httpx.Client(follow_redirects=False, verify=_ssl_context(), limits=_HTTP_TOOL_LIMITS)
        _sync_http_pools[sni] = c
        return c


def _pooled_async_http_client(sni: str) -> httpx.AsyncClient:
    """Return a per-loop pooled AsyncClient isolated by SNI hostname to avoid TLS SNI cross-reuse."""
    loop = asyncio.get_running_loop()
    pools = _async_http_pools.get(loop)
    if pools is None:
        pools = {}
        _async_http_pools[loop] = pools
    c = pools.get(sni)
    if c is not None and not c.is_closed:
        return c
    if len(pools) >= _HTTP_POOL_MAX_HOSTS:
        oldest_key = next(iter(pools))
        old = pools.pop(oldest_key)
        try:
            asyncio.create_task(old.aclose())
        except RuntimeError:
            pass
    c = httpx.AsyncClient(follow_redirects=False, verify=_ssl_context(), limits=_HTTP_TOOL_LIMITS)
    pools[sni] = c
    return c


def _is_ip_literal(url: str) -> bool:
    host = urlsplit(url or "").hostname
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def http_send(nid: str, method: str, url: str, body: str, extra: Dict[str, str]) -> Any:
    """The request of an HTTP Tool node or an Agent node's HTTP tool, with its URL and body already rendered."""
    url, ip = public_address(url, config.http_tool_allow_private(), "HTTP_TOOL_URL_BLOCKED", node=nid)
    target, headers, ext = pinned_request(url, ip)
    u = urlsplit(url); auth = (unquote(u.username), unquote(u.password or "")) if u.username else None  # user:pass@ in the URL
    timeout = config.http_tool_timeout()
    req_headers = {"Content-Type": "application/json", **extra, **headers}
    payload = body.encode() if body else None
    if httpx.Client is _ORIG_HTTPX_CLIENT:
        c = _pooled_http_client(ext.get("sni_hostname", ""))
        r = c.send(c.build_request(method, target, content=payload, headers=req_headers, timeout=timeout, extensions=ext), auth=auth)
    else:
        with httpx.Client(timeout=timeout, follow_redirects=False) as c:
            r = c.send(c.build_request(method, target, content=payload, headers=req_headers, extensions=ext), auth=auth)
    try: return r.json()
    except Exception: return r.text


async def ahttp_send(nid: str, method: str, url: str, body: str, extra: Dict[str, str]) -> Any:
    """Async counterpart of `http_send` with SNI-isolated connection pooling and literal-IP fast path."""
    if _is_ip_literal(url):
        url, ip = public_address(url, config.http_tool_allow_private(), "HTTP_TOOL_URL_BLOCKED", node=nid)
    else:
        url, ip = await asyncio.to_thread(public_address, url, config.http_tool_allow_private(), "HTTP_TOOL_URL_BLOCKED", node=nid)
    target, headers, ext = pinned_request(url, ip)
    u = urlsplit(url); auth = (unquote(u.username), unquote(u.password or "")) if u.username else None
    timeout = config.http_tool_timeout()
    req_headers = {"Content-Type": "application/json", **extra, **headers}
    payload = body.encode() if body else None
    if httpx.AsyncClient is _ORIG_HTTPX_ASYNC_CLIENT:
        c = _pooled_async_http_client(ext.get("sni_hostname", ""))
        r = await c.send(c.build_request(method, target, content=payload, headers=req_headers, timeout=timeout, extensions=ext), auth=auth)
    else:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as c:
            r = await c.send(c.build_request(method, target, content=payload, headers=req_headers, extensions=ext), auth=auth)
    try: return r.json()
    except Exception: return r.text


def node_fn(node: Dict[str, Any], resolve: Optional[Resolver] = None, usage: Optional[UsageSink] = None,
            resume: Optional[Dict[str, Any]] = None, effects: Optional[Effects] = None, ports: Optional[Ports] = None):
    """resolve(credential_id) -> decrypted credential; bound to the run's user by the service layer.
    usage(node_id, record): optional sink for LLM token usage.
    effects: idempotency keys for side effects: HTTP Tool nodes send `Idempotency-Key`.
    ports: user-bound services (knowledge base search, MCP calls; /0013)."""
    ports = ports or Ports()
    t, d = node["type"], node.get("data", {})
    offline = ports.mock_models or config.demo_mode()  # the public demo never calls a model provider
    if t == "llm":
        def fn(state):
            cred = None
            if d.get("credential_id") and not offline:
                if resolve is None: raise LLMError("Node uses a credential but no resolver is available")
                cred = resolve(d["credential_id"])
            report = (lambda u: usage(node["id"], u)) if usage else None
            tokens = token_stream(node["id"])
            files = list(attachments.records(state, d))
            if (storage_binding := storage_files.binding_of(d)) is not None:
                if ports.storage_read is None:
                    raise AppError("STORAGE_GRANT_DENIED")
                file_id = storage_files.resolve_file_id(storage_binding, state)
                scoped = {**storage_binding, **({storage_files.SCOPE: d[storage_files.SCOPE]} if storage_files.SCOPE in d else {})}
                files.append(storage_files.as_attachment_record(ports.storage_read(scoped, file_id)))
            extra = {"files": files, "load": ports.attachment} if files else {}  # only when the node sends files
            try:
                prompt = render(d.get("prompt", ""), state)
                if d.get("fallback") is not None and not offline:
                    from . import model_policy
                    def emit(attempt):
                        try:
                            from langgraph.config import get_stream_writer
                            get_stream_writer()({"node": node["id"], "model_attempt": attempt})
                        except RuntimeError: pass  # direct engine/unit call outside a streamed run
                    out = model_policy.run(d, cred, resolve,
                        lambda model, credential: call_llm(prompt, model, credential, report, None, locale=ports.locale, **extra),
                        tokens, emit, ports.cancelled)
                else:
                    out = call_llm(prompt, d.get("model", "gpt-4o-mini"), cred, report, tokens, mock=offline, locale=ports.locale, **extra)
                return {d["output_field"]: out}
            finally:
                if tokens: tokens.flush()
    elif t == "human":
        def fn(state):
            # resume = {"node", "value"} for the node the run paused at; consumed once so a loop back here pauses again.
            # A wave keeps one answer per node in `answers`.
            bag = (resume or {}).get("answers")
            if isinstance(bag, dict) and node["id"] in bag:
                return {d["output_field"]: bag.pop(node["id"])}
            if resume is not None and resume.get("node") == node["id"] and "value" in resume:
                return {d["output_field"]: resume.pop("value")}
            prompt = render(d.get("prompt", ""), state)
            if effects is not None:
                effects.hold({"node": node["id"], "kind": "approval", "prompt": prompt, "label": d.get("label") or node["id"]})
            raise Interrupt(node["id"], prompt)
    elif t == "tool":
        def fn(state):
            if d.get("mode") == "http":
                if config.demo_mode(): raise AppError("DEMO_NODE_DISABLED", node="HTTP Tool")
                res = http_call(node["id"], d, state, effects.headers(node["id"]) if effects else {})
            elif d.get("mode") == "code":
                res = code_call(node["id"], d, state, ports)
            else:
                res = call_tool(TOOLS[d["function"]], state, effects.key(node["id"]) if effects else None, ports.locale)
            return {d["output_field"]: res}
    elif t == "retriever":
        def fn(state):
            if ports.retrieve is None: raise RuntimeError("Retriever nodes need a knowledge base service")
            query = render(d.get("query", ""), state)
            from . import embeddings
            with embeddings.collect((lambda u: usage(node["id"], u)) if usage else None):  # query embedding counts on this node
                return {d["output_field"]: ports.retrieve(d["knowledge_base_id"], query, int(d.get("top_k") or 4))}
    elif t == "mcp":
        def fn(state):
            from . import browser_approval
            from . import browser_recipes
            recipe=bool(d.get(browser_recipes.MARKER));group='recipe' if recipe else node['id']
            if recipe and (ports.test or ports.mock_models):return {d['output_field']:{'status':'dry_run','operation':d['tool']}}
            if recipe and (ports.browser is None or not ports.browser.is_browser(d['server_id'])):raise AppError('BROWSER_RUNTIME_UNAVAILABLE')
            arguments=browser_recipes.arguments(d,state) if recipe else render_args(d.get('arguments') or {},state)
            key=effects.key(node['id']) if effects else None
            ticket=ports.prepare_browsers(group,key or node['id'],[{'index':0,'server_id':d['server_id'],'tool':d['tool'],'arguments':arguments}]).get(0)
            result=browser_approval.check(ports,effects,node['id'],group,ticket,d['server_id'],d['tool'],arguments,bool(d.get('approval')))
            result=result if result is not None else ports.call_mcp(d['server_id'],d['tool'],arguments,key,group=group,ticket=ticket)
            if recipe and (not isinstance(result,dict) or result.get('status')!='confirmed'):
                outcome=(result.get('approval_outcome') or result.get('status')) if isinstance(result,dict) else 'invalid_result'
                error = AppError('MCP_TOOL_FAILED',reason='Browser recipe stopped: '+str(outcome))
                from .browser_presentation import detail
                error.browser = detail(d['tool'], result if isinstance(result, dict) else {'status': 'failed_before_effect'})
                raise error
            return {d['output_field']:result}
    elif t == "dataset":
        def fn(state):
            if ports.dataset_call is None:
                raise AppError("DATASET_GRANT_DENIED")
            raw = d.get("arguments", {})
            args = render_args(raw, state)
            if d["operation"] in {"find_rows", "aggregate_rows"}:
                dataset_nodes.check_mapped_filters(node["id"], raw, args, state)
            key = effects.key(node["id"]) if effects is not None else None
            try:
                result = ports.dataset_call(d, args, key)
            except AppError as exc:
                details = exc.details or {}
                if exc.code == "DATASET_FILTER_INVALID" and "position" in details:
                    raise dataset_nodes.filter_error(node["id"], details["position"], details["field"], group=details.get("group")) from exc
                raise
            return {d["output_field"]: result}
    elif t == "storage":
        def fn(state):
            if ports.storage_call is None:
                raise AppError("STORAGE_GRANT_DENIED")
            op = d.get("operation", "read_file")
            scoped = {**d, "operation": op}
            if op == "read_file":
                args = {"file_id": storage_files.resolve_file_id(d, state)}
            elif op == "write_file":
                raw_content = d.get("content")
                if isinstance(raw_content, (dict, list)):
                    content = render_args(raw_content, state)
                else:
                    content = render(str(raw_content or ""), state)
                args = {"filename": render(str(d.get("filename") or ""), state), "content": content}
            else:
                args = {"query": render(str(d.get("query") or ""), state), "limit": d.get("limit", 20)}
            key = effects.key(node["id"]) if effects is not None and op == "write_file" else None
            return {d["output_field"]: ports.storage_call(scoped, args, key)}
    elif t == "decision":
        fn = decisions.node_fn(node, resolve, usage, offline=offline)
    elif t == "foreach":
        fn = foreach.node_fn(node)
    elif t in agents.TYPES:  # an Agent node and its expanded steps
        fn = agents.node_fn(node, resolve, usage, effects, ports, offline, token_stream, resume)
    elif t == "email" and config.demo_mode():
        def fn(state): raise AppError("DEMO_NODE_DISABLED", node="Send email")
    elif t == "email":
        fn = emails.node_fn(node, resolve, (lambda: effects.key(node["id"])) if effects else (lambda: None), ports)
    else:  # start, condition, end, join, subgraph entry/exit -> passthrough
        def fn(state):
            return {}
    return fn


def anode_fn(node: Dict[str, Any], resolve: Optional[Resolver] = None, usage: Optional[UsageSink] = None,
             resume: Optional[Dict[str, Any]] = None, effects: Optional[Effects] = None, ports: Optional[Ports] = None):
    """Build an async (or fast pure sync) node executor for non-blocking LangGraph execution."""
    ports = ports or Ports()
    t, d = node["type"], node.get("data", {})
    offline = ports.mock_models or config.demo_mode()
    sync_fn = node_fn(node, resolve, usage, resume, effects, ports)

    if t == "llm":
        if call_llm is not _llm_mod.call_llm:
            async def patched_llm(state):
                return await asyncio.to_thread(sync_fn, state)
            return patched_llm

        async def llm_fn(state):
            cred = None
            if d.get("credential_id") and not offline:
                if resolve is None: raise LLMError("Node uses a credential but no resolver is available")
                cred = await asyncio.to_thread(resolve, d["credential_id"])
            report = (lambda u: usage(node["id"], u)) if usage else None
            tokens = token_stream(node["id"])
            files = list(attachments.records(state, d))
            if (storage_binding := storage_files.binding_of(d)) is not None:
                if ports.storage_read is None:
                    raise AppError("STORAGE_GRANT_DENIED")
                file_id = storage_files.resolve_file_id(storage_binding, state)
                scoped = {**storage_binding, **({storage_files.SCOPE: d[storage_files.SCOPE]} if storage_files.SCOPE in d else {})}
                rec = await asyncio.to_thread(ports.storage_read, scoped, file_id)
                files.append(storage_files.as_attachment_record(rec))
            extra = {"files": files, "load": ports.attachment} if files else {}
            try:
                prompt = render(d.get("prompt", ""), state)
                if d.get("fallback") is not None and not offline:
                    from . import model_policy
                    def emit(attempt):
                        try:
                            from langgraph.config import get_stream_writer
                            get_stream_writer()({"node": node["id"], "model_attempt": attempt})
                        except RuntimeError: pass
                    out = await model_policy.arun(
                        d, cred, resolve,
                        lambda model, credential: acall_llm(prompt, model, credential, report, None, locale=ports.locale, **extra),
                        tokens, emit, ports.cancelled,
                    )
                else:
                    out = await acall_llm(prompt, d.get("model", "gpt-4o-mini"), cred, report, tokens, mock=offline, locale=ports.locale, **extra)
                return {d["output_field"]: out}
            finally:
                if tokens: tokens.flush()
        return llm_fn

    if t == "tool" and d.get("mode") == "http":
        async def http_fn(state):
            if config.demo_mode(): raise AppError("DEMO_NODE_DISABLED", node="HTTP Tool")
            extra_headers = effects.headers(node["id"]) if effects else {}
            res = await ahttp_send(node["id"], d.get("method", "GET"), render(d.get("url", ""), state), render(d.get("body", ""), state), extra_headers)
            return {d["output_field"]: res}
        return http_fn

    if t == "decision":
        return decisions.anode_fn(node, resolve, usage, offline=offline)

    if t in agents.TYPES:
        from . import agent_async
        return agent_async.anode_fn(node, resolve, usage, effects, ports, offline, token_stream, resume)

    if t in ("tool", "retriever", "mcp", "dataset", "storage", "email"):
        async def offloaded(state):
            return await asyncio.to_thread(sync_fn, state)
        return offloaded

    return sync_fn
