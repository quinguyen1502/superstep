"""Export a workflow as one readable, runnable LangGraph Python file.

`to_python` writes the plain LangGraph equivalent of the canvas, for people learning how a graph is written in code:
the state as a `TypedDict`, one function per node, `build_graph()` with `add_node` / `add_edge` /
`add_conditional_edges`, and a `main()` that runs an example. The file imports nothing from Superstep; it runs with
`pip install langgraph`, offline with a mock model unless `LLM_PROVIDER` is set (owner, Q1).

The graph is read through `templates.sanitize`, so no credential, knowledge base, server, channel, approver or
secret-like value reaches the file. Retriever, MCP and Send email nodes call the studio's services through environment
variables. A node credential is an LLM_CRED_<n> slot. Approval channels, deadlines and AI review are included when a
node has them. Managed connections read MANAGED_<n> JSON from the environment.
A Subgraph node becomes its child workflow's own compiled graph, added as a node (Q3). An Agent node becomes the
studio's own expansion: an entry node, a model node and a tool node in a loop with two routers,
and an end node; approval is `interrupt()`, and its knowledge base and MCP tools use the same stubs. Comments are
English (Q2).
The output is a pure function of its input: the same graph gives the same bytes.
"""
from __future__ import annotations
import ast, builtins, inspect, keyword, re
from typing import Dict, List, Optional
from .browser_export import PY_RUNTIME
from .dataset_export import DatasetExport
from .dataset_export_runtime import PY_DATASET
from .dataset_python_standalone import python_standalone
from .export_common import RECURSION, Export, Graph as _Graph, GraphWriter, camel as _camel, number as _number, slug
from .export_runtime import PY_APPROVAL, PY_MANAGED
from .python_export_agents import AGENT, AGENT_FILES, HANDOFF, _PythonAgentMixin
from .python_export_nodes import _PythonNodesMixin
from .python_export_services import HTTP, OFFLINE_SERVICE, REDUCER_CODE, STUBS
from .python_export_templates import (DECIDE, FALLBACK, FALLBACK_FILES, FILES, MODEL, PY_TYPES, REDUCERS,
                                    RESERVED, ROUTING, RULE, TEMPLATES, WIDTH, _doc, _rule, lit)
from .storage_export import PY_STORAGE
from .tools import TOOLS


class _Writer(_PythonNodesMixin, _PythonAgentMixin, GraphWriter):
    RESERVED = frozenset(RESERVED)

    def __init__(self, name: str, version: Optional[int], children: Dict[str, dict], example: Optional[dict], datasets: DatasetExport | None = None):
        super().__init__(name, version, children, example, datasets)
        self.extra: Dict[str, str] = {}  # tool helpers: name -> source
        self.imports: set = set()  # modules the tool functions use
        self.taken: set = set()  # names the tool functions define

    def write(self, raw: dict) -> Export:
        for g in [raw, *self.children.values()]:  # tool functions are copied in under their own names
            for n in g.get("nodes") or []:
                d = (n.get("data") or {}) if isinstance(n, dict) else {}
                if n.get("type") == "tool" and d.get("mode", "function") == "function": self.tool_source(d.get("function") or "")
                if n.get("type") == "agent":  # an Agent node's built-in tools; its steps are timed
                    self.imports.add("time")
                    for t in d.get("tools") or []:
                        if isinstance(t, dict) and t.get("source") == "builtin": self.tool_source(t.get("function") or "")
        main, graphs = self.prepare(raw, self.taken)
        self.body(graphs, main)
        self.lines = [_rule(m.group(1)) if (m := RULE.fullmatch(ln)) else ln for ln in self.lines]
        head = self.header()
        self.lines = head + self.lines
        spans = {nid: [[a + len(head), b + len(head)] for a, b in r] for nid, r in self.spans.items()}
        return Export("\n".join(self.lines).rstrip("\n") + "\n", spans, self.expanded_names(main), f"{slug(self.title, 'workflow')}.py",
                      self.datasets.manifest() if self.datasets.bindings else None)

    def tool_source(self, name: str) -> None:
        fn = TOOLS.get(name)
        if fn is None or name in self.extra: return
        src = "\n".join(ln for ln in inspect.getsource(fn).split("\n") if not ln.startswith("@"))
        module = inspect.getmodule(fn)
        used = {n.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Name)}
        consts = []
        for ref in sorted(used):
            v = getattr(module, ref, None)
            if v is None or ref in dir(builtins) or ref == name: continue
            if inspect.ismodule(v): self.imports.add(v.__name__)
            elif isinstance(v, (dict, list, tuple, str, int, float)): consts.append(f"{ref} = {lit(v)}"); self.taken.add(ref)
        self.extra[name] = ("\n".join(consts) + "\n\n\n" if consts else "") + src.rstrip()
        self.taken.add(name)

    def header(self) -> List[str]:
        v = f" (version {self.version})" if self.version is not None else ""
        names = {n.id for n in ast.walk(ast.parse("\n".join(self.lines))) if isinstance(n, ast.Name)}
        uses = lambda n: n in names  # noqa: E731
        pip = "pip install langgraph" + (" httpx" if uses("httpx") else "")
        if "dataset" in self.uses:
            pip += " sqlalchemy pydantic 'psycopg[binary]'"
        doc = [f'"""{_doc(self.title)}{v}: a LangGraph graph exported from Superstep.', "",
               "The graph on the canvas, written as code: the state, one function per node, and build_graph(), which",
               "connects them. Run it:", "", f"    {pip}", f"    python {slug(self.title, 'workflow')}.py", ""]
        if "agent" in self.uses:
            doc += ["LLM and Agent nodes use an offline mock model unless LLM_PROVIDER is set (see call_llm and call_agent below).", ""]
        elif "model" in self.uses:
            doc += ["LLM nodes use an offline mock model unless LLM_PROVIDER is set (see call_llm below).", ""]
        if "code" in self.uses:
            doc += ["Code nodes run here as written on the canvas, without the studio's sandbox: read them first.", ""]
        doc += ["Credentials, knowledge bases, MCP servers and approval channels are not exported.", '"""',
                "from __future__ import annotations", ""]
        std = sorted(m for m in {"hashlib", "ipaddress", "json", "os", "re", "select", "smtplib", "socket", "ssl", "string", "sys", "time", "unicodedata", "uuid", *self.imports} if uses(m))
        typing = sorted(n for n in ("Annotated", "Any", "Dict", "List", "Optional", "TypedDict") if uses(n))
        out = [f"import {m}" for m in std] + ([f"from typing import {', '.join(typing)}"] if typing else []) + [""]
        mail = [line for n, line in (("EmailMessage", "from email.message import EmailMessage"),
                                      ("formataddr", "from email.utils import formataddr"),
                                      ("quote", "from urllib.parse import quote")) if uses(n)]
        if mail: out = out[:-1] + mail + [""]
        if uses("httpx"): out += ["import httpx", ""]
        lg = [line for name, line in (("InMemoryCache", "from langgraph.cache.memory import InMemoryCache"),
                                      ("MemorySaver", "from langgraph.checkpoint.memory import MemorySaver")) if uses(name)]
        graph = [n for n in ("END", "START", "StateGraph") if uses(n)]
        if graph: lg.append(f"from langgraph.graph import {', '.join(graph)}")
        types = [n for n in ("CachePolicy", "Command", "RetryPolicy", "interrupt") if uses(n)]
        if types: lg.append(f"from langgraph.types import {', '.join(types)}")
        if "dataset" in self.uses: lg.append("from langchain_core.runnables import RunnableConfig")
        return doc + out + lg + [""]

    def body(self, graphs: List[_Graph], main: _Graph) -> None:
        if "templates" in self.uses: self.add(TEMPLATES.rstrip())
        if "model" in self.uses: self.add("\n" + MODEL.rstrip())
        if "fallback" in self.uses: self.add("\n" + FALLBACK.rstrip())
        if "http" in self.uses: self.add(HTTP.rstrip())
        if "dataset" in self.uses:
            self.add("\nDATASET_BINDINGS = " + lit(self.datasets.bindings))
            self.add(PY_DATASET.rstrip())
            self.add(python_standalone().rstrip())
        if "storage" in self.uses:
            self.add("\n\n# --- Storage ----------------------------------------------------------------------------------------------")
            self.add("# Connect to Superstep's Public v1 Storage API with SUPERSTEP_URL and scoped sttok_ tokens.")
            if cols := getattr(self, "storage_collections", None):
                self.add(f"# Collections: {', '.join(cols.values())} (set <PREFIX>_ID and <PREFIX>_TOKEN).")
            if fvars := getattr(self, "storage_files", None):
                self.add(f"# Static files: {', '.join(fvars.values())}.")
            self.add(PY_STORAGE.rstrip())
        if "agent" in self.uses: self.add("\n" + AGENT.rstrip())
        if "handoff" in self.uses: self.add("\n" + HANDOFF.rstrip() + f"\nMAX_HANDOFFS = {self.max_handoffs(main.raw)}")
        if "files" in self.uses: self.add("\n" + FILES.rstrip() + (AGENT_FILES.rstrip() if "agent" in self.uses else ""))
        if "fallback_files" in self.uses: self.add(FALLBACK_FILES.rstrip())
        if "routing" in self.uses: self.add("\n" + ROUTING.rstrip())
        if "decide" in self.uses: self.add("\n" + DECIDE.rstrip())
        if "approval" in self.uses: self.add("\n" + PY_APPROVAL.rstrip())
        stubs = [k for k in STUBS if k in self.uses and k != "managed_operation"]
        if stubs or "managed_operation" in self.uses:
            self.add("\n\n# --- Studio services ------------------------------------------------------------------------------------")
            self.add("# These nodes use services of the Superstep server. The stubs keep the graph running; replace them.")
            if stubs: self.add(OFFLINE_SERVICE.rstrip())
            if "retrieve" in stubs:
                self.add("\n\n# Knowledge bases: before a real run set SUPERSTEP_URL, SUPERSTEP_TOKEN and <PREFIX>_ID for")
                self.add(f"# {', '.join(getattr(self, 'knowledge_bases', {}).values())}. Nodes and tools on the same knowledge base share a prefix.")
            if "call_mcp_tool" in stubs:
                self.add("\n\n# MCP servers: before a real run set <PREFIX>_URL (and <PREFIX>_HEADERS if the server needs them) for")
                self.add(f"# {', '.join(getattr(self, 'mcp_servers', {}).values())}. MCP nodes and tools on the same Superstep server share a prefix.")
                self.add('MCP_PROTOCOL = "2025-06-18"')
            for k in stubs: self.add(STUBS[k].rstrip())
        if "managed_operation" in self.uses:
            self.add(PY_MANAGED.rstrip())
        if names := self.export_env_names():
            self.add("# Environment names for this file: " + " ".join(names))
        if "browser" in self.uses:
            self.add("\n\n# --- Browser ---------------------------------------------------------------------------------------------")
            self.add("# Secrets are read from the environment at run time. BROWSER_POLICY has no tokens, passwords or cookies.")
            self.add(f"BROWSER_POLICY = {lit(self.browser_policies)}")
            self.add(PY_RUNTIME.rstrip())
        if self.extra:
            self.add("\n\n# --- Tool functions -------------------------------------------------------------------------------------")
            for src in self.extra.values(): self.add("\n\n" + src)
        reducers = [k for k in REDUCERS if k in self.uses]
        if reducers:
            self.add("\n\n# --- Reducers -------------------------------------------------------------------------------------------")
            self.add("# A reducer says how a node's output combines with the field's current value. Without one, the new")
            self.add("# value replaces the old one, and two parallel branches writing the same field in one step is an error.")
            for k in reducers: self.add(REDUCER_CODE[k].rstrip())
        for g in graphs: self.graph(g, g is main)
        self.run(main)

    # -- one graph --
    def graph(self, g: _Graph, is_main: bool) -> None:
        cls = "State" if is_main else self.built[g.wid][2]
        build = "build_graph" if is_main else self.built[g.wid][1]
        what = "Graph" if is_main else f'Subgraph "{_doc(g.title)}"'
        self.add(f"\n\n# {'=' * (WIDTH - 2)}")
        self.add(f"# {what}")
        self.add(f"# {'=' * (WIDTH - 2)}")
        notes = [i for i in g.order() if g.nodes[i]["type"] == "note"]
        for nid in notes:
            s = len(self.lines) + 1
            text = str((g.nodes[nid].get("data") or {}).get("text") or "").strip()
            self.add("\n# Note on the canvas:")
            for ln in text.splitlines() or [""]: self.add(f"#   {ln.rstrip()}" if ln.strip() else "#")  # every kind of line break
            if is_main: self.span(nid, s + 1)
        self.state(g, cls, is_main)
        for nid in g.order():
            if nid in g.names:
                s = len(self.lines) + 1
                self.node(g, nid, cls)
                if is_main: self.span(nid, s + 2)  # skip the two blank lines before the code
        self.build(g, cls, build, is_main)

    def state(self, g: _Graph, cls: str, is_main: bool) -> None:
        fields = self.all_fields(g)
        self.add("")
        self.add("")
        if is_main:
            self.add("# The state is a dict shared by every node. A node returns only the fields it changes, and LangGraph")
            self.add("# merges them into the state. total=False: a field is missing until a node or the input sets it.")
        else:
            self.add("# A subgraph has its own state. It shares fields with the parent graph by name: the parent passes them")
            self.add("# in, and the fields the subgraph changed come back when it ends.")
        chats = [a["chat"] for a in g.agents.values()]
        rows = [(f["name"], self.ann(f)) for f in fields] + [(c, "int") for c in g.cursors.values()] + [(c, "Optional[dict]") for c in chats]
        if self.has_handoffs(g):  # the pending hand-off, the run's count, and the agent a chat continues with
            rows += [(self.HANDOFF_FIELD, "Optional[dict]"), (self.COUNT_FIELD, "int"), (self.START_FIELD, "str")]
        if rows and all(n.isidentifier() and not keyword.iskeyword(n) for n, _ in rows):
            self.add(f"class {cls}(TypedDict, total=False):")
            for n, a in rows:
                why = "  # loop position of a For each node" if n in g.cursors.values() else "  # an Agent node's conversation" if n in chats else \
                    {self.HANDOFF_FIELD: "  # a hand-off on its way to the next agent", self.COUNT_FIELD: "  # hand-offs so far in this run",
                     self.START_FIELD: "  # input: start at this agent (a chat continues with the agent that answered last)"}.get(n, "")
                self.add(f"    {n}: {a}{why}")
        else:
            body = ", ".join(f"{lit(n)}: {a}" for n, a in rows)
            self.add(f"{cls} = TypedDict({lit(cls)}, {{{body}}}, total=False)")


    def ann(self, f: dict) -> str:
        typ = PY_TYPES.get(f.get("type", "string"), "Any")
        r = f.get("reducer") or "replace"
        return f"Annotated[{typ}, {REDUCERS[r]}]" if r in REDUCERS else typ


    @staticmethod
    def start_router(build: str, is_main: bool) -> str: return "route_start" if is_main else f"route_start_{build}"

    def build(self, g: _Graph, cls: str, build: str, is_main: bool) -> None:
        name = lambda i: "END" if g.nodes[i]["type"] == "end" else lit(g.names[i])  # noqa: E731
        leave = lambda i: lit(g.agents[i]["exit"]) if i in g.agents else lit(g.names[i])  # an Agent node's edges leave from its end node  # noqa: E731
        cache = any(_number((n.get("data") or {}).get("cache_ttl"), int) is not None for n in g.nodes.values())
        if (rec := self.start_receivers(g)):
            first = [name(e["target"]) for s in g.nodes if g.nodes[s]["type"] == "start" for e in g.out(s) if g.nodes[e["target"]]["type"] != "join"]
            self.add("")
            self.add("")
            self.add(f"{self.start_router(build, is_main).upper()}_AGENTS = {lit([g.names[r] for r in rec])}  # the agents a chat may continue with")
            self.add("")
            self.add("")
            self.add(f"def {self.start_router(build, is_main)}(state: {cls}) -> list:")
            self.add(f"    \"\"\"Where the run starts: the agent named in {self.START_FIELD}, if it is one a hand-off reaches, else the first node.\"\"\"")
            self.add(f"    if state.get({lit(self.START_FIELD)}) in {self.start_router(build, is_main).upper()}_AGENTS:")
            self.add(f"        return [state[{lit(self.START_FIELD)}]]")
            self.add(f"    return [{', '.join(first)}]")
        self.add("")
        self.add("")
        if is_main:
            self.add("def build_graph(checkpointer=None):")
            self.add('    """The graph: nodes, then edges. compile() checks it and returns a runnable graph."""')
        else:
            self.add(f"def {build}():")
            self.add(f'    """The subgraph "{_doc(g.title)}". It has no checkpointer of its own: it uses the parent\'s."""')
        self.add(f"    builder = StateGraph({cls})")
        for nid in g.order():
            if nid not in g.names: continue
            n = g.nodes[nid]; d = n.get("data") or {}; s = len(self.lines) + 1
            fn = g.names[nid]
            if n["type"] == "subgraph":
                ref = g.refs.get(nid) or ""
                fn = f"{self.built[ref][1]}()" if ref in self.built else g.names[nid]  # missing: the node raises LookupError
            kw = []
            retry = d.get("retry") if isinstance(d.get("retry"), dict) else {}
            if (attempts := _number(retry.get("max_attempts"), int)) is not None:
                wait = _number(retry.get("initial_interval"))
                kw.append(f"retry_policy=RetryPolicy(max_attempts={attempts}, "
                          f"initial_interval={0.5 if wait is None else wait}, backoff_factor=1.0, jitter=False)")
            if (ttl := _number(d.get("cache_ttl"), int)) is not None:
                kw.append(f"cache_policy=CachePolicy(ttl={ttl})")
            if self.inputs(g, nid):
                kw.append(f"input_schema={_camel(g.names[nid])}Input")
            self.add(f"    builder.add_node({lit(g.names[nid])}, {fn}{''.join(', ' + k for k in kw)})")
            if n["type"] == "agent":
                for step in ("model", "tool", "exit", "handoff"):
                    if step in g.agents[nid]: self.add(f"    builder.add_node({lit(g.agents[nid][step])}, {g.agents[nid][step]})")
            if (timeout := _number(d.get("timeout"))) is not None:
                self.add(f"    # The studio stops {g.names[nid]} after {timeout} s; LangGraph has no timeout for a node that blocks.")
            if is_main: self.span(nid, s)
        self.add("")
        joins = [i for i in g.order() if g.nodes[i]["type"] == "join"]
        first_edge = True
        for nid in g.order():
            n = g.nodes[nid]
            if n["type"] in ("end", "note"): continue
            out = g.out(nid)
            src = "START" if n["type"] == "start" else leave(nid)
            s = len(self.lines) + 1
            if n["type"] == "agent":
                a = {k: lit(v) for k, v in g.agents[nid].items()}
                self.add("    # The Agent node's loop: the model, then each tool call it asks for, then back to the model.")
                self.add(f"    builder.add_edge({lit(g.names[nid])}, {a['model']})")
                more = f", \"handoff\": {a['handoff']}" if "handoff" in a else ""
                self.add(f"    builder.add_conditional_edges({a['model']}, route_{g.agents[nid]['model']}, {{\"tool\": {a['tool']}, \"done\": {a['exit']}{more}}})")
                self.add(f"    builder.add_conditional_edges({a['tool']}, route_{g.agents[nid]['tool']}, {{\"tool\": {a['tool']}, \"model\": {a['model']}}})")
                if "handoff" in a:
                    to = ", ".join(f"{lit(h['node'])}: {lit(h['node'])}" for h in self.handoff_tools(g, nid))
                    self.add(f"    builder.add_conditional_edges({a['handoff']}, route_{g.agents[nid]['handoff']}, {{{to}}})  # hand-offs")
            if n["type"] in ("condition", "foreach") and out:
                if first_edge and n["type"] == "condition":
                    self.add("    # A conditional edge: the router returns a label, and the map says which node it leads to.")
                    first_edge = False
                mapping = ", ".join(f"{lit(e.get('label'))}: {name(e['target'])}" for e in out)
                self.add(f"    builder.add_conditional_edges({src}, route_{g.names[nid]}, {{{mapping}}})")
            elif n["type"] == "start" and self.start_receivers(g):
                targets = [e["target"] for e in out if g.nodes[e["target"]]["type"] != "join"]
                every = ", ".join(dict.fromkeys([name(t) for t in targets] + [lit(g.names[r]) for r in self.start_receivers(g)]))
                self.add(f"    # A chat continues with the agent that answered last: {self.START_FIELD} in the input starts there.")
                self.add(f"    builder.add_conditional_edges(START, {self.start_router(build, is_main)}, [{every}])")
            else:
                targets = [e["target"] for e in out if g.nodes[e["target"]]["type"] != "join"]
                if len(targets) > 1:
                    self.add("    # Several edges from one node: the targets run in parallel, in the same step.")
                for tgt in targets: self.add(f"    builder.add_edge({src}, {name(tgt)})")
            if is_main:
                self.span(nid, s)
                for e in out:
                    if g.nodes[e["target"]]["type"] == "end": self.span(e["target"], len(self.lines))
        for j in joins:
            srcs = [("START" if g.nodes[e["source"]]["type"] == "start" else leave(e["source"]))
                    for e in g.edges if e["target"] == j and e["source"] in g.nodes]
            s = len(self.lines) + 1
            self.add(f"    # Fan-in: {g.names[j]} waits for all of {', '.join(x.strip(chr(34)) for x in srcs)}.")
            self.add(f"    builder.add_edge([{', '.join(srcs)}], {lit(g.names[j])})")
            if is_main: self.span(j, s)
        if is_main:
            extra = ", cache=InMemoryCache()" if cache else ""
            self.add("    # The checkpointer saves the state after every step, so a run paused by interrupt() can resume.")
            self.add(f"    return builder.compile(checkpointer=checkpointer{extra})")
        else:
            self.add(f"    return builder.compile({'cache=InMemoryCache()' if cache else ''})")

    def run(self, main: _Graph) -> None:
        inp, answers, budget = self.example_run(main)
        has_human = "human" in self.uses
        self.add("")
        self.add("")
        self.add(f"# {'=' * (WIDTH - 2)}")
        self.add("# Run it")
        self.add(f"# {'=' * (WIDTH - 2)}")
        self.add("")
        self.add(f"EXAMPLE_INPUT = {lit(inp)}")
        if has_human:
            self.add("# Answers for the Human nodes, in order. When a node has none left, main() asks on the terminal.")
            self.add(f"EXAMPLE_ANSWERS = {lit(answers)}")
        self.add("")
        self.add("")
        self.add("def main() -> None:")
        if "dataset" in self.uses:
            self.add('    if sys.argv[1:] == ["--setup-datasets"]:')
            self.add("        setup_datasets(create=True)")
            self.add('        print("Dataset storage is ready.")')
            self.add("        return")
            self.add("    setup_datasets(create=False)")
        self.add("    graph = build_graph(MemorySaver())")
        cfg = '{"configurable": {"thread_id": "example"}' + (f', "recursion_limit": {RECURSION + budget}' if budget else "") + "}"
        self.add("    # thread_id names this run in the checkpointer" + ("; For each loops need more steps than the default 25." if budget else "."))
        self.add(f"    config = {cfg}")
        if has_human:
            self.add("    answers = {node: list(values) for node, values in EXAMPLE_ANSWERS.items()}")
            self.add("")
            self.add("    def answer_for(request: dict) -> str:")
            self.add("        queue = answers.get(request[\"node\"]) or []")
            if "approval" in self.uses:
                self.add("        if queue:")
                self.add("            value = queue.pop(0)")
                self.add("        else:  # a queued example answer never notifies and never waits out a deadline")
                self.add("            notify_approval(request)")
                self.add("            value = wait_approval(request)")
            else:
                self.add("        value = queue.pop(0) if queue else input(f\"{request['question']}\\n> \")")
            self.add("        print(f\">> {request['node']}: {value}\")")
            self.add("        return value")
            self.add("")
            self.add("    payload = EXAMPLE_INPUT")
            self.add("    while True:")
            self.add("        waiting = []")
            self.add("        # stream_mode=\"updates\": what each node returned, step by step (subgraphs=True: inside subgraphs too).")
            self.add("        for _, update in graph.stream(payload, config, stream_mode=\"updates\", subgraphs=True):")
            self.add("            for node, delta in update.items():")
            self.add("                if node == \"__interrupt__\":")
            self.add("                    waiting += [i for i in delta if i.id not in {w.id for w in waiting}]")
            self.add("                else:")
            self.add("                    print(f\"[{node}] {json.dumps(delta, ensure_ascii=False, default=str)}\")")
            self.add("        if not waiting:")
            self.add("            break")
            self.add("        if len(waiting) == 1:")
            self.add("            payload = Command(resume=answer_for(waiting[0].value))")
            self.add("        else:  # several Human nodes wait at once (parallel branches): answer each by its interrupt id")
            self.add("            payload = Command(resume={i.id: answer_for(i.value) for i in waiting})")
        else:
            self.add("    # stream_mode=\"updates\": what each node returned, step by step (subgraphs=True: inside subgraphs too).")
            self.add("    for _, update in graph.stream(EXAMPLE_INPUT, config, stream_mode=\"updates\", subgraphs=True):")
            self.add("        for node, delta in update.items():")
            self.add("            print(f\"[{node}] {json.dumps(delta, ensure_ascii=False, default=str)}\")")
        self.add("    print(\"Final state:\", json.dumps(graph.get_state(config).values, ensure_ascii=False, default=str, indent=2))")
        self.add("")
        self.add("")
        self.add('if __name__ == "__main__":')
        self.add("    main()")


def to_python(wf: dict, name: str, version: Optional[int] = None, children: Optional[Dict[str, dict]] = None,
              example: Optional[dict] = None, *, datasets: DatasetExport | None = None) -> Export:
    """The LangGraph Python file for workflow `wf`. `children`: subgraph workflow id -> graph (every level, already
    loaded with the viewer's access). `example`: {"input": {...}, "answers": {node id: [answers]}} for main()."""
    return _Writer(name, version, children or {}, example, datasets).write(wf)
