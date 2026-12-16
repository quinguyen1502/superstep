"""Async Agent node executors bridging non-blocking model and HTTP tool rounds."""
from __future__ import annotations

import asyncio
import copy
import json
import time
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlencode

from ..core import config
from ..core.errors import AppError
from . import agents, llm as _llm_mod
from .agent_graph import (
    DEFAULT_ROUNDS, FAILED, NO_MORE, RESULT_CHARS, STEP_CHARS,
    arg_error, handoff_specs, owner, parameters, private, slot_channel, slot_index, specs,
)
from .effects import Effects
from .limits import safe_error
from .nodes import ahttp_send
from .ports import Ports
from .templating import refs, render


async def _ahttp_request(nid: str, t: Dict[str, Any], args: Dict[str, Any], state: Dict[str, Any], headers: Dict[str, str]) -> Any:
    method, tpl_url, tpl_body = (t.get("method") or "GET").upper(), t.get("url") or "", t.get("body") or ""
    ctx = {**state, "args": args}
    url, body = render(tpl_url, ctx), render(tpl_body, ctx)
    uses_args = any(r.field == "args" for r in refs(tpl_url) + refs(tpl_body))
    if not tpl_body and method in ("POST", "PUT", "PATCH"):
        body = json.dumps(args, ensure_ascii=False)
    elif method == "GET" and args and not uses_args:
        url += ("&" if "?" in url else "?") + urlencode({k: agents.text(v) for k, v in args.items()})
    return await ahttp_send(nid, method, url, body, headers)


def anode_fn(node: Dict[str, Any], resolve=None, usage=None, effects: Optional[Effects] = None, ports: Optional[Ports] = None,
             offline: bool = False, tokens: Optional[Callable[[str], Any]] = None, resume: Optional[Dict[str, Any]] = None) -> Callable[[dict], Any]:
    """Return async executable callable (or fast sync callable for pure state nodes) for Agent graph nodes."""
    ports = ports or Ports()
    t, d, nid = node["type"], node.get("data") or {}, node["id"]
    key = private(owner(node))
    sync_fn = agents.node_fn(node, resolve, usage, effects, ports, offline, tokens, resume)

    if t in ("agent", "agent_join", "agent_handoff", "agent_exit"):
        return sync_fn

    if t == "agent_model":
        if agents.call_agent is not _llm_mod.call_agent:
            async def patched_model(state):
                return await asyncio.to_thread(sync_fn, state)
            return patched_model

        limit = d.get("max_rounds", DEFAULT_ROUNDS)

        async def amodel(state):
            p = copy.deepcopy(state.get(key) or {})
            hit = p.get("rounds", 0) >= limit
            cred = None
            if d.get("credential_id") and not offline:
                if resolve is None:
                    raise RuntimeError("Node uses a credential but no resolver is available")
                cred = await asyncio.to_thread(resolve, d["credential_id"])
            buf = tokens(nid) if tokens else None
            hand = {h["name"]: h for h in d.get("handoff_tools") or []}
            can = bool(hand) and not hit and (state.get(agents.COUNT_KEY) or 0) < d.get("max_handoffs", 5)
            if hand and not can and not hit and not p.get("no_more"):
                ms = p.setdefault("messages", [])
                if ms and ms[0].get("role") == "system":
                    ms[0] = {**ms[0], "content": f"{ms[0]['content']}\n\n{NO_MORE}"}
                else:
                    ms.insert(0, {"role": "system", "content": NO_MORE})
                p["no_more"] = True
            try:
                msgs = p.get("messages") or []
                extra = {"load": ports.attachment} if any(m.get("files") for m in msgs) else {}
                tool_defs = None if hit else specs(d) + (handoff_specs(d) if can else [])
                out, calls = await _llm_mod.acall_agent(
                    msgs, tool_defs, d.get("model") or "gpt-4o-mini", cred,
                    (lambda u: usage(nid, u)) if usage else None, buf, mock=offline, locale=ports.locale,
                    parallel=False if d.get("parallel_tool_calls") is False else None, **extra,
                )
            finally:
                if buf:
                    buf.flush()
            prep, early = agents._plan_model_round(node, state, d, nid, key, p, out, calls, hit, can, hand, ports, effects)
            if early is not None:
                return early
            owner_id, group_key, batch, norm_calls, configured = prep
            tickets = await asyncio.to_thread(ports.prepare_browsers, owner_id, group_key, batch) if batch else {}
            return agents._apply_model_tickets(p, out, hit, norm_calls, configured, tickets, ports, key)
        return amodel

    by_name = {x.get("name"): x for x in d.get("tools") or [] if isinstance(x, dict)}
    index, channel = slot_index(nid), slot_channel(node)

    async def atool(state):
        pending = ((state.get(key) or {}).get("pending")) or []
        if index > len(pending):
            return {}
        call = pending[index - 1]
        tool, args = by_name.get(call["name"]), call.get("_resolved_args", call.get("args"))
        bad = None if tool is None else call.get("_binding_error") or arg_error(parameters(tool), call.get("args"))
        if tool is not None and tool.get("source") == "http" and not bad and not tool.get("approval"):
            t0 = time.perf_counter()
            if config.demo_mode():
                status, result = "error", f"{FAILED}: {safe_error(AppError('DEMO_NODE_DISABLED', node='HTTP Tool'))}"
            else:
                try:
                    value = await _ahttp_request(nid, tool, args, state, effects.headers(nid) if effects else {})
                    status, result = "ok", agents.text(value)
                except Exception as e:
                    if getattr(e, "fenced", False):
                        raise
                    status, result = "error", f"{FAILED}: {safe_error(e)}"
            ms = round((time.perf_counter() - t0) * 1000, 2)
            trace_args = agents.trace_arguments(ports, tool, args)
            step = {"tool": call["name"], "args": trace_args, "status": status, "ms": ms, "result": agents.shorten(result, STEP_CHARS)}
            message = {"role": "tool", "tool_call_id": call["id"], "name": call["name"], "content": agents.shorten(result, RESULT_CHARS)}
            return {channel: {"index": index, "message": message, "step": step,
                              "last": {"kind": "tool", "round": (state.get(key) or {}).get("rounds", 0), **step}}}
        return await asyncio.to_thread(sync_fn, state)
    return atool
