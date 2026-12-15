"""Agent node graph schema, validation, subgraph/handoff expansion, snapshots, and routing."""
from __future__ import annotations

import copy
import re
from typing import Any, Callable, Dict, List, Optional

from langgraph.types import Send

from ..core import config
from . import browser_recipes, dataset_nodes, storage_files, subgraphs, web_contract
from .errors import ValidationError
from .issues import Issue
from .locale import by_locale
from .state_schema import state_schema
from .tools import PARAMETERS, TOOLS

PREFIX, SEP = "agent:", "/"
MODEL, TOOL, JOIN, EXIT, HANDOFF = "__model", "__tool", "__join", "__exit", "__handoff"
HANDOFF_KEY, COUNT_KEY = PREFIX + "__handoff", PREFIX + "__handoffs"
START_INPUT, START_KEY = "__start_agent", PREFIX + "__start"
NOT_RUN = "Not run: the conversation was handed off"
HANDOFF_NOTE = "The conversation was handed off to you by {source}.{reason} Continue it and answer the person yourself."
NO_MORE = "You cannot hand the conversation off again in this run: answer the person yourself."
TYPES = ("agent", "agent_model", "agent_tool", "agent_exit", "agent_join", "agent_handoff")
ROUTERS = ("agent_model", "agent_join", "agent_handoff")
SOURCES = ("mcp", "http", "builtin", "knowledge", "workflow", "dataset", "storage")
DEFAULT_ROUNDS, MAX_ROUNDS, MAX_CALLS_PER_ROUND = 5, 25, 8
RESULT_CHARS = 8000
STEP_CHARS = 2000
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
QUERY = {"type": "object", "properties": {"query": {"type": "string", "description": "What to search for"}}, "required": ["query"]}
REASON = {"type": "object", "properties": {"reason": {"type": "string", "description": "Why the conversation is handed off"}}}
APPROVED, REJECTED = "approved", "rejected"
FAILED = "The tool failed"
ASK = by_locale("agent.ask")
JSON_TYPES = {"string": str, "number": (int, float), "integer": int, "boolean": bool, "array": list, "object": dict}


def private(nid: str) -> str:
    return PREFIX + nid


def visible(state: Dict[str, Any]) -> Dict[str, Any]:
    """State without the agents' conversations (the run's output, the trace)."""
    return {k: v for k, v in state.items() if not k.startswith(PREFIX)}


def owner(node: Dict[str, Any]) -> str:
    """The Agent node an expanded step belongs to."""
    return (node.get("data") or {}).get("agent_of") or node["id"]


def agent_of_step(nid: str) -> Optional[str]:
    """`A` for `A/__tool`, `A/__tool/2` or `A/__join`. Approvals and test answers use the Agent node's id."""
    if not isinstance(nid, str):
        return None
    if nid.endswith(SEP + JOIN):
        return nid[:-(len(SEP) + len(JOIN))] or None
    head, _, rest = nid.rpartition(SEP + TOOL)
    if head and (rest == "" or (rest[:1] == SEP and rest[1:].isdigit())):
        return head
    return None


def slot_index(nid: str) -> int:
    """1 for `A/__tool/1`. A bare `A/__tool` is slot 1."""
    rest = nid.rpartition(SEP + TOOL)[2] if isinstance(nid, str) else ""
    return int(rest[1:]) if rest[:1] == SEP and rest[1:].isdigit() else 1


def slot_id(agent: str, n: int) -> str:
    return f"{agent}{SEP}{TOOL}{SEP}{n}"


def slot_channel(node: Dict[str, Any]) -> str:
    """State key a tool slot writes. Parallel slots must not share `agent:A`."""
    return f"{private(owner(node))}#{slot_index(node['id'])}"


def wave_size(data: Dict[str, Any]) -> int:
    """Calls of this round that start together. Off forces 1 regardless of env."""
    if data.get("parallel_tool_calls") is False:
        return 1
    return config.agent_parallel_tools()


def step_of(delta: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """What an agent step did for its `node_finished` event."""
    return next((v["last"] for k, v in delta.items() if k.startswith(PREFIX) and isinstance(v, dict) and v.get("last") is not None), None)


def field_list(v: Any) -> List[str]:
    return [f for f in v if isinstance(f, str)] if isinstance(v, list) else []


def parameters(t: Dict[str, Any]) -> Dict[str, Any]:
    src = t.get("source")
    if src == "knowledge":
        return QUERY
    if src == "dataset":
        return dataset_nodes.agent_parameters(t)
    if src == "storage":
        return storage_files.agent_parameters(t)
    if src == "builtin":
        return PARAMETERS.get(t.get("function") or "") or {"type": "object", "properties": {}}
    if src == "workflow":
        if browser_recipes.parsed(t.get("snapshot") or {}) is not None:
            return browser_recipes.input_schema(t["snapshot"])
        props, want = state_schema(t.get("snapshot") or {})["properties"], field_list(t.get("inputs"))
        return {"type": "object", "properties": {f: props.get(f) or {"type": "string"} for f in want}, "required": want}
    p = t.get("parameters")
    p = p if isinstance(p, dict) and p else {"type": "object", "properties": {}}
    if t.get("url_binding") and web_contract.binding(t).source != "model":
        p = copy.deepcopy(p)
        p.get("properties", {}).pop("url", None)
        p["required"] = [name for name in p.get("required", []) if name != "url"]
    return p


def specs(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The tools as the model sees them."""
    return [{"name": t.get("name") or "", "description": t.get("description") or "", "parameters": parameters(t)}
            for t in d.get("tools") or [] if isinstance(t, dict)]


def handoff_specs(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The hand-off tools as the model sees them: `transfer_to_<target>` with an optional reason."""
    return [{"name": h["name"], "description": h.get("description") or f"Hand the conversation to {h['label']}", "parameters": REASON}
            for h in d.get("handoff_tools") or []]


def _handoff_tools(nid: str, d: Dict[str, Any], labels: Dict[str, str], taken: set) -> List[Dict[str, Any]]:
    """[{name, target, label, description}] for the node's valid targets; names stay unique among its tools."""
    from . import handoffs
    out, used = [], set(taken)
    for h in handoffs.targets(d):
        t = h["target"]
        if t == nid or t not in labels:
            continue
        base = "transfer_to_" + (re.sub(r"[^A-Za-z0-9_-]+", "_", labels[t]).strip("_").lower() or re.sub(r"[^A-Za-z0-9_-]+", "_", t))
        base = base[:60]
        name, i = base, 2
        while name in used:
            name, i = f"{base[:58]}_{i}", i + 1
        used.add(name)
        out.append({"name": name, "target": t, "label": labels[t], "description": str(h.get("description") or "")})
    return out


def arg_error(schema: Dict[str, Any], args: Any) -> Optional[str]:
    """Required properties and JSON types of the top-level arguments."""
    if not isinstance(args, dict):
        return "arguments must be a JSON object"
    props = schema.get("properties") or {}
    missing = [k for k in schema.get("required") or [] if k not in args]
    if missing:
        return f"missing argument(s): {', '.join(missing)}"
    for k, v in args.items():
        want = (props.get(k) or {}).get("type") if isinstance(props.get(k), dict) else None
        if not isinstance(want, str) or want not in JSON_TYPES or v is None:
            continue
        ok = isinstance(v, JSON_TYPES[want]) and not (want in ("number", "integer") and isinstance(v, bool))
        if not ok:
            return f"argument {k} must be of type {want}"
    return None


def errors(nid: str, d: Dict[str, Any], schema: List[Dict[str, Any]]) -> List[str]:
    """Settings errors of one Agent node."""
    errs, types = [], {f["name"]: f.get("type", "string") for f in schema}
    if not str(d.get("prompt") or "").strip():
        errs.append(Issue("AGENT_PROMPT_MISSING", node=nid))
    r = d.get("max_rounds", DEFAULT_ROUNDS)
    if not isinstance(r, int) or isinstance(r, bool) or not 1 <= r <= MAX_ROUNDS:
        errs.append(Issue("AGENT_ROUNDS", node=nid, max=MAX_ROUNDS))
    for key, want in (("steps_field", "list"), ("history_field", "list")):
        f = d.get(key)
        if f and types and f not in types:
            errs.append(Issue("AGENT_FIELD_UNKNOWN", node=nid, key=key, field=f))
        elif f and types and types[f] != want:
            errs.append(Issue("AGENT_FIELD_NOT_LIST", node=nid, key=key, field=f))
    tools = d.get("tools")
    if not isinstance(tools, list) or not tools:
        return errs + [Issue("AGENT_TOOLS_MISSING", node=nid)]
    seen = set()
    for i, t in enumerate(tools, 1):
        if not isinstance(t, dict):
            errs.append(Issue("AGENT_TOOL_NOT_OBJECT", node=nid, index=i))
            continue
        name, src = t.get("name") or "", t.get("source")
        who = {"node": nid, "tool": name or i}
        if not NAME_RE.match(name):
            errs.append(Issue("AGENT_TOOL_NAME", **who))
        elif name in seen:
            errs.append(Issue("AGENT_TOOL_DUPLICATE", node=nid, tool=name))
        seen.add(name)
        if src not in SOURCES:
            errs.append(Issue("AGENT_TOOL_SOURCE", **who, source=src))
            continue
        if src == "mcp" and not (t.get("server_id") and t.get("tool")):
            errs.append(Issue("AGENT_TOOL_MCP", **who))
        if "url_binding" in t:
            try:
                if src != "mcp" or t.get("tool") not in {"navigate", "fetch"}:
                    raise ValueError()
                web_contract.binding(t)
            except (ValueError, TypeError):
                errs.append(Issue("AGENT_TOOL_PARAMETERS", **who))
        if src == "builtin" and t.get("function") not in TOOLS:
            errs.append(Issue("AGENT_TOOL_FUNCTION", **who, function=t.get("function")))
        if src == "knowledge":
            if not t.get("knowledge_base_id"):
                errs.append(Issue("AGENT_TOOL_KB", **who))
            k = t.get("top_k", 4)
            if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= 20:
                errs.append(Issue("AGENT_TOOL_TOP_K", **who))
        if src == "dataset" and not dataset_nodes.valid_agent(dataset_nodes.agent_binding(t)):
            errs.append(Issue("AGENT_TOOL_DATASET", **who))
        if src == "storage" and not storage_files.valid_agent_tool(t):
            errs.append(Issue("AGENT_TOOL_STORAGE", **who))
        if src == "workflow":
            if not t.get("workflow_id"):
                errs.append(Issue("AGENT_TOOL_WORKFLOW", **who))
            for key, code in (("inputs", "AGENT_TOOL_INPUTS"), ("outputs", "AGENT_TOOL_OUTPUTS")):
                v, names = t.get(key), field_list(t.get(key))
                bad = v is not None and (not isinstance(v, list) or len(names) != len(v) or len(set(names)) != len(names) or not all(names))
                if bad or (key == "outputs" and not names):
                    errs.append(Issue(code, **who))
        if src == "http":
            if not t.get("url"):
                errs.append(Issue("AGENT_TOOL_URL", **who))
            if (t.get("method") or "GET").upper() not in METHODS:
                errs.append(Issue("AGENT_TOOL_METHOD", **who, methods=", ".join(METHODS)))
        p = t.get("parameters")
        if p is not None and (not isinstance(p, dict) or not isinstance(p.get("properties", {}), dict) or p.get("type", "object") != "object"):
            errs.append(Issue("AGENT_TOOL_PARAMETERS", **who))
    return errs


def needs_approval(d: Dict[str, Any]) -> bool:
    return any(isinstance(t, dict) and t.get("approval") for t in d.get("tools") or [])


def templates(d: Dict[str, Any]) -> List[str]:
    """Templates rendered with the run state."""
    out = [d.get("system_prompt") or "", d.get("prompt") or ""]
    for t in d.get("tools") or []:
        if isinstance(t, dict) and t.get("source") == "http":
            out += [t.get("url") or "", t.get("body") or ""]
        if isinstance(t, dict) and isinstance(t.get("url_binding"), dict) and t["url_binding"].get("source") == "state":
            out.append(t["url_binding"].get("value") or "")
    return out


def fields(d: Dict[str, Any]) -> List[str]:
    return [f for f in (d.get("output_field"), d.get("steps_field")) if f]


def has_agents(wf: Dict[str, Any]) -> bool:
    return any(isinstance(n, dict) and n.get("type") == "agent" and not (n.get("data") or {}).get("agent_expanded") for n in wf.get("nodes", []))


def expand(wf: Dict[str, Any]) -> Dict[str, Any]:
    """Expand each Agent node into model, tool, join, handoff, and exit steps (idempotent)."""
    if not has_agents(wf):
        return wf
    out = copy.deepcopy(wf)
    nodes, edges = out["nodes"], out.get("edges") or []
    from . import handoffs
    labels = {n["id"]: (n.get("data") or {}).get("label") or n["id"] for n in nodes if isinstance(n, dict) and n.get("type") == "agent"}
    cap = handoffs.limit(wf)
    for n in [n for n in nodes if isinstance(n, dict) and n.get("type") == "agent" and not (n.get("data") or {}).get("agent_expanded")]:
        a, d = n["id"], n.get("data") or {}
        label = d.get("label") or a
        n["data"] = {**d, "agent_expanded": True}
        inner = {k: v for k, v in d.items() if k not in ("label", "cache_ttl", "input_fields")}
        hand = _handoff_tools(a, d, labels, {t.get("name") for t in d.get("tools") or [] if isinstance(t, dict)})
        if hand:
            inner = {**inner, "handoff_tools": hand, "max_handoffs": cap}
        lean = {**inner, "tools": [{**t, "snapshot": {"state": t["snapshot"].get("state") or []}}
                                   if isinstance(t, dict) and isinstance(t.get("snapshot"), dict) else t for t in d.get("tools") or []]}

        def step(suffix, typ, name, data):
            return {"id": f"{a}{SEP}{suffix}", "type": typ, "position": n.get("position"),
                    "data": {**data, "label": f"{label} › {name}", "agent_of": a, "agent_label": label}}

        n["data"] = {**n["data"], "tools": lean["tools"]} if "tools" in d else n["data"]
        slots = [step(f"{TOOL}{SEP}{i}", "agent_tool", "tool", inner) for i in range(1, MAX_CALLS_PER_ROUND + 1)]
        if hand:
            lean = {**lean, "handoff_tools": hand, "max_handoffs": cap}
        nodes += [step(MODEL, "agent_model", "model", lean), *slots, step(JOIN, "agent_join", "join", lean), step(EXIT, "agent_exit", "end", lean)]
        m, j, x = f"{a}{SEP}{MODEL}", f"{a}{SEP}{JOIN}", f"{a}{SEP}{EXIT}"
        edges[:] = [{**e, "source": x} if e.get("source") == a else e for e in edges]
        edges += [{"id": f"{a}{SEP}e-model", "source": a, "target": m},
                  {"id": f"{a}{SEP}e-done", "source": m, "target": x, "label": "done"},
                  {"id": f"{a}{SEP}e-back", "source": j, "target": m, "label": "model"}]
        if hand:
            h = f"{a}{SEP}{HANDOFF}"
            nodes.append(step(HANDOFF, "agent_handoff", "hand-off", lean))
            edges += [{"id": f"{a}{SEP}e-handoff", "source": m, "target": h, "label": "handoff"}]
            edges += [{"id": f"{a}{SEP}e-to-{x['target']}", "source": h, "target": x["target"], "label": x["target"]} for x in hand]
        for i in range(1, MAX_CALLS_PER_ROUND + 1):
            sid = slot_id(a, i)
            edges += [{"id": f"{a}{SEP}e-slot-{i}", "source": m, "target": sid},
                      {"id": f"{a}{SEP}e-join-{i}", "source": sid, "target": j}]
    out["edges"] = edges
    return out


def snapshot(wf: Dict[str, Any], load: subgraphs.Loader, self_id: Optional[str] = None,
             version: Optional[Callable[[str, Dict[str, Any]], Optional[int]]] = None) -> Dict[str, Any]:
    """Copy each workflow tool's latest saved child workflow into `snapshot` and `version`."""
    sent = [t for n in wf.get("nodes", []) if isinstance(n, dict) for t in (n.get("data") or {}).get("tools") or []
            if isinstance(t, dict) and ("snapshot" in t or "version" in t)]
    if sent:
        wf = copy.deepcopy(wf)
        for n in wf["nodes"]:
            for t in (n.get("data") or {}).get("tools") or [] if isinstance(n, dict) else []:
                if isinstance(t, dict):
                    t.pop("snapshot", None)
                    t.pop("version", None)
    if not subgraphs.tool_refs(wf):
        return wf
    errs = subgraphs.check(wf, load, self_id)
    if errs:
        raise ValidationError(errs)

    def snap(w: Dict[str, Any]) -> Dict[str, Any]:
        out = copy.deepcopy(w)
        for _, t in subgraphs.tool_refs(out):
            raw = load(t["workflow_id"]) or {}
            t["snapshot"] = snap(subgraphs.expand(raw, load, t["workflow_id"]))
            t["version"] = version(t["workflow_id"], raw) if version else None
        return out

    return snap(wf)


def step_budget(wf: Dict[str, Any]) -> int:
    """Extra LangGraph steps needed by Agent nodes in this workflow."""
    from . import handoffs
    total, most, any_hand = 0, 0, False
    for n in wf.get("nodes", []):
        if isinstance(n, dict) and n.get("type") == "agent":
            r = (n.get("data") or {}).get("max_rounds", DEFAULT_ROUNDS)
            r = r if isinstance(r, int) and not isinstance(r, bool) and 1 <= r <= MAX_ROUNDS else DEFAULT_ROUNDS
            cost = r * (1 + 2 * MAX_CALLS_PER_ROUND) + 3
            total += cost
            most = max(most, cost)
            any_hand = any_hand or bool(handoffs.targets(n.get("data") or {}))
    if any_hand:
        total += handoffs.limit(wf) * (most + 2)
    return total


def router(node: Dict[str, Any]):
    """Router function for agent_model, agent_join, and agent_handoff nodes."""
    key, agent, data = private(owner(node)), owner(node), node.get("data") or {}
    back = "done" if node["type"] == "agent_model" else "model"
    if node["type"] == "agent_handoff":
        return lambda state: (state.get(HANDOFF_KEY) or {}).get("to")

    def route(state):
        if node["type"] == "agent_model" and (state.get(key) or {}).get("handoff"):
            return "handoff"
        pending = ((state.get(key) or {}).get("pending")) or []
        if not pending:
            return back
        n = min(len(pending), wave_size(data))
        return [Send(slot_id(agent, i), dict(state)) for i in range(1, n + 1)]

    return route
