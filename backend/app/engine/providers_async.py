"""Async provider helpers using per-loop pooled HTTP clients and LangChain async invocations."""
from __future__ import annotations
import asyncio
import json
import weakref
from typing import Any, Callable, Dict, List, Optional, Tuple
import httpx
from . import providers
from .providers import Provider, ProviderError
from .usage import estimate_tokens, make_usage

_async_pools: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient]" = weakref.WeakKeyDictionary()


def _pooled_async_client() -> httpx.AsyncClient:
    """Return one long-lived connection-pooled AsyncClient per running event loop."""
    loop = asyncio.get_running_loop()
    client = _async_pools.get(loop)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(timeout=60, limits=providers._HTTP_LIMITS)
        _async_pools[loop] = client
    return client


def _http_patched() -> bool:
    return providers.http_client is not providers._default_http_client


async def arequest(provider: str, method: str, url: str, headers: Dict[str, str], body: Any = None, model: str = "") -> Dict[str, Any]:
    """Perform an async outbound JSON request using the loop's pooled client (or patched sync factory)."""
    if _http_patched():
        return await asyncio.to_thread(providers.request, provider, method, url, headers, body, model)
    try:
        r = await _pooled_async_client().request(method, url, headers=headers, json=body)
    except httpx.HTTPError as e:
        raise ProviderError("PROVIDER_UNREACHABLE", provider, type(e).__name__, base_url=str(url)) from None
    providers._raise_for_status(provider, r, model)
    try:
        return r.json()
    except ValueError:
        raise ProviderError("PROVIDER_BAD_RESPONSE", provider, "invalid JSON") from None


async def ainvoke(provider: Provider, prompt: str, model: str, cred: Dict[str, Any],
                  on_token: Optional[Callable[[str], None]] = None,
                  images: Optional[List[Dict[str, str]]] = None) -> Tuple[str, Dict[str, Any]]:
    """Async counterpart of `Provider.invoke`, preserving test monkeypatches."""
    if "invoke" in provider.__dict__ or _http_patched():
        return await asyncio.to_thread(provider.invoke, prompt, model, cred, on_token, images=images)
    model = model or provider.default_model
    if isinstance(provider, providers.PlainHTTP) and hasattr(provider, "_complete_url"):
        data = await arequest(provider.id, "POST", provider._complete_url(cred), provider.auth_headers(cred),
                              provider._complete_body(prompt, model, images), model=model)
        out, usage = provider._parse_complete(data, prompt, model)
        if on_token and out:
            on_token(out)
        return out, usage
    if isinstance(provider, providers.PlainHTTP):
        return await asyncio.to_thread(provider.invoke, prompt, model, cred, on_token, images=images)
    ask = providers._lc_messages([{"role": "user", "content": prompt, "images": images}]) if images else prompt
    try:
        if on_token is None:
            msg = await provider.chat_model(cred, model).ainvoke(ask)
        else:
            msg = None
            async for chunk in provider.chat_model(cred, model, **provider.stream_kwargs).astream(ask):
                if (d := providers._text(chunk.content)):
                    on_token(d)
                msg = chunk if msg is None else msg + chunk
            if msg is None:
                raise ProviderError("PROVIDER_BAD_RESPONSE", provider.id, "empty stream")
    except ProviderError:
        raise
    except Exception as e:
        mapped = provider.map_error(e, model) or providers._map_http_error(e, provider.id, model, provider.base(cred, provider.default_base_url))
        raise mapped from None
    out = providers._text(msg.content)
    u = getattr(msg, "usage_metadata", None) or {}
    usage = make_usage(provider.id, model, u["input_tokens"], u["output_tokens"]) if u else \
        make_usage(provider.id, model, estimate_tokens(prompt), estimate_tokens(out), estimated=True)
    return out.strip(), usage


async def ainvoke_tools(provider: Provider, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]], model: str,
                        cred: Dict[str, Any], on_token: Optional[Callable[[str], None]] = None,
                        parallel: Optional[bool] = None) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
    """Async counterpart of `Provider.invoke_tools`, preserving test monkeypatches."""
    if "invoke_tools" in provider.__dict__ or _http_patched():
        return await asyncio.to_thread(provider.invoke_tools, messages, tools, model, cred, on_token, parallel=parallel)
    model = model or provider.default_model
    if isinstance(provider, providers.Anthropic):
        data = await arequest(provider.id, "POST", provider._complete_url(cred), provider.auth_headers(cred),
                              provider._tools_body(messages, tools, model, parallel), model=model)
        out, calls, usage = provider._parse_tools(data, model)
        if on_token and out:
            on_token(out)
        return out, calls, usage
    try:
        m = provider.chat_model(cred, model, **(provider.stream_kwargs if on_token else {}))
        if tools:
            extra = {"parallel_tool_calls": False} if parallel is False and provider.parallel_tool_calls_flag else {}
            m = m.bind_tools([{"type": "function", "function": t} for t in tools], **extra)
        lc_msgs = providers._lc_messages(messages)
        if on_token is None:
            msg = await m.ainvoke(lc_msgs)
        else:
            msg = None
            async for chunk in m.astream(lc_msgs):
                if (d := providers._text(chunk.content)):
                    on_token(d)
                msg = chunk if msg is None else msg + chunk
            if msg is None:
                raise ProviderError("PROVIDER_BAD_RESPONSE", provider.id, "empty stream")
    except ProviderError:
        raise
    except Exception as e:
        mapped = provider.map_error(e, model) or providers._map_http_error(e, provider.id, model, provider.base(cred, provider.default_base_url))
        raise mapped from None
    out = providers._text(msg.content).strip()
    calls = [{"id": c.get("id") or f"call_{i}", "name": c.get("name") or "", "args": c.get("args") or {}} for i, c in enumerate(getattr(msg, "tool_calls", None) or [])]
    u = getattr(msg, "usage_metadata", None) or {}
    usage = make_usage(provider.id, model, u["input_tokens"], u["output_tokens"]) if u else \
        make_usage(provider.id, model, estimate_tokens(json.dumps(messages, ensure_ascii=False)), estimate_tokens(out), estimated=True)
    return out, calls, usage


async def adecide(provider: providers.TypeSafe, body: Dict[str, Any], cred: Dict[str, Any]) -> Dict[str, Any]:
    """Async counterpart of `TypeSafe.decide`, preserving test monkeypatches."""
    if "decide" in provider.__dict__ or _http_patched():
        return await asyncio.to_thread(provider.decide, body, cred)
    data = await arequest(provider.id, "POST", provider._decide_url(cred), provider.auth_headers(cred), body, model=body.get("model", ""))
    return provider._parse_decide(data)
