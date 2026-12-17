"""Compile workflow JSON {nodes, edges, state} into a LangGraph StateGraph."""
from __future__ import annotations
import re, string
from typing import Annotated, Any, Dict, List, Optional, TypedDict
from langgraph.cache.memory import InMemoryCache
from langgraph.graph import StateGraph, START, END
from . import agents, foreach, handoffs, browser_recipes
from .errors import ValidationError
from .node_policy import add_node_kwargs, alimit, input_schema, limit, needs_cache
from .nodes import anode_fn, node_fn
from .reducers import fn_of
from .templating import resolve_path
from .validator import validate

TYPE_MAP = {"string": str, "number": float, "integer": int, "boolean": bool, "object": dict, "list": list}


def pick_branch(value: str, labels: List[str]) -> Optional[str]:
    """Condition label for `value`, independent of label order: exact match, then case-insensitive
    after trimming spaces and punctuation, then the longest label found as a whole word. A tie between two longest
    whole-word labels is ambiguous: None, so the default edge (or an error) applies."""
    if value in labels: return value
    norm = lambda x: x.strip().strip(string.punctuation + " ").casefold()
    for k in labels:
        if norm(k) and norm(k) == norm(value): return k
    hits = [k for k in labels if norm(k) and re.search(rf"(?<!\w){re.escape(norm(k))}(?!\w)", value.casefold())]
    if not hits: return None
    best = max(len(norm(k)) for k in hits)
    top = [k for k in hits if len(norm(k)) == best]
    return top[0] if len(top) == 1 else None


def compile_workflow(wf: Dict[str, Any], resolve=None, usage=None, entry=None, resume=None, effects=None, checkpointer=None, ports=None,
                     *, async_nodes: bool = False):
    """entry: start the graph at this node (or these nodes, run in parallel) instead of Start (resuming a paused or
    recovered run, /0021). effects: idempotency keys + node-result ledger.
    checkpointer: LangGraph saver, used by the runtime to observe superstep checkpoints."""
    entries = set([entry] if isinstance(entry, str) else (entry or []))
    errs = validate(wf, code_environment=ports.code_environment if ports else None)
    if errs:
        from .subgraphs import readable  # expanded subgraph nodes by label
        raise ValidationError(readable(errs, wf))
    wf=browser_recipes.prepare(wf)
    def annotation(f):
        typ = TYPE_MAP.get(f.get("type", "string"), str); fn = fn_of(f)
        return Annotated[typ, fn] if fn else Optional[typ]  # reducer fields: LangGraph combines parallel writes
    ann = {f["name"]: annotation(f) for f in wf.get("state", [])}
    ann.update({foreach.cursor(n["id"]): Optional[int] for n in wf["nodes"] if n.get("type") == "foreach"})  # loop positions
    ann.update({agents.private(n["id"]): Optional[dict] for n in wf["nodes"] if n.get("type") == "agent"})  # agent conversations
    ann.update({agents.slot_channel(n): Optional[dict] for n in wf["nodes"] if n.get("type") == "agent_tool"})  # one wave's tool results
    if any(n.get("type") == "agent_handoff" for n in wf["nodes"]):  # the pending hand-off and the run's count
        ann.update({agents.HANDOFF_KEY: Optional[dict], agents.COUNT_KEY: Optional[int], agents.START_KEY: Optional[str]})
    receivers = handoffs.continues(wf) if agents.HANDOFF_KEY in ann else set()  # where a chat may start
    State = TypedDict("State", ann, total=False)  # type: ignore
    g = StateGraph(State)
    nodes = {n["id"]: n for n in wf["nodes"] if n.get("type") != "note"}  # notes are canvas comments
    joins = {nid for nid, n in nodes.items() if n["type"] == "join"}
    for nid, n in nodes.items():
        fn = (anode_fn if async_nodes else node_fn)(n, resolve, usage, resume, effects, ports)
        if effects:
            wrap = effects.awrap if async_nodes else effects.wrap
            fn = wrap(n, fn, cache=(lambda state, n=n: ports.cache_mcp(n, state)) if ports is not None else None)
        data = n.get("data") or {}
        timeout = data.get("timeout")
        if isinstance(timeout, (int, float)) and not isinstance(timeout, bool):
            fn = (alimit if async_nodes else limit)(fn, float(timeout), nid)
        kw = add_node_kwargs(data)
        if (schema := input_schema(data, ann)) is not None:
            kw["input_schema"] = schema
        g.add_node(nid, fn, **kw)
    for nid, n in nodes.items():
        out = [e for e in wf["edges"] if e["source"] == nid and e["target"] in nodes]
        if nid in entries or (not entries and n["type"] == "start"):
            g.add_edge(START, nid)
        if n["type"] == "start" and receivers and not entries:  # start router: a chat goes back to its agent
            plain = [e["target"] for e in out]
            def start(state, plain=plain, receivers=receivers):
                to = state.get(agents.START_KEY)
                return to if to in receivers else plain
            g.add_conditional_edges(nid, start, sorted(set(plain) | receivers))
        elif n["type"] == "end":
            g.add_edge(nid, END)
        elif n["type"] == "foreach":
            g.add_conditional_edges(nid, foreach.router(nid), {e["label"]: e["target"] for e in out})
        elif n["type"] in agents.ROUTERS:
            # unlabeled edges (a model step to its tool slots) exist so the validator can see the slots; Send picks them
            g.add_conditional_edges(nid, agents.router(n), {e["label"]: e["target"] for e in out if e.get("label")})
        elif n["type"] == "condition":
            field = n["data"]["field"].strip()
            mapping = {e["label"]: e["target"] for e in out}
            default = n["data"].get("default") or ("default" if "default" in mapping else None)
            label = n["data"].get("label") or nid
            def router(state, field=field, mapping=mapping, default=default, nid=nid, label=label):
                raw = resolve_path(state, field)
                v = ("" if raw is None else str(raw).lower() if isinstance(raw, bool) else str(raw)).strip()
                if (k := pick_branch(v, list(mapping))) is not None: return k
                if default and default in mapping: return default
                raise ValueError(f"Condition '{label}' ({nid}): value {field}='{v[:100]}' matches no label {list(mapping)} and there is no default")
            g.add_conditional_edges(nid, router, mapping)
        else:
            for e in out:
                if e["target"] not in joins: g.add_edge(nid, e["target"])  # several edges = parallel branches
    for j in joins:  # fan-in: the Join runs once, after every incoming branch finished
        if j in entries: continue
        g.add_edge([e["source"] for e in wf["edges"] if e["target"] == j and e["source"] in nodes], j)
    cache = InMemoryCache() if needs_cache(list(nodes.values())) else None
    return g.compile(checkpointer=checkpointer, **({} if cache is None else {"cache": cache}))
