"""Python export templates and code generation for Agent nodes and hand-offs."""
from __future__ import annotations
from . import agents, approval_policy, attachments, dataset_nodes
from .browser_export import export_binding
from .export_common import Graph as _Graph, number as _number, one_line as _one_line
from .python_export_templates import _doc, lit
from .templating import refs

AGENT_FILES = '''

def call_agent_files(messages: list, tools: Optional[list], model: str, slot=None) -> tuple:
    """call_agent() for a conversation whose user message carries `files`."""
    files = [f for m in messages if m["role"] == "user" for f in m.get("files") or []]
    if resolve_model(None, slot)[0] is None:
        text, calls = mock_agent(messages, tools, model)
        return (f"{text}\\n{files_note(files)}" if text and files else text), calls
    out = []
    for m in messages:
        if m.get("files"):
            text, images = with_files(m["content"], m["files"])
            m = {"role": "user", "content": text, "images": images}
        out.append(m)
    return call_agent(out, tools, model, slot)
'''

HANDOFF = r'''
# --- Hand-offs -----------------------------------------------------------------------------------------------
# An Agent node with hand-off targets offers the model one transfer_to_<agent> tool per target. Calling one ends the
# agent: its hand-off node records who takes over, and a conditional edge goes to that agent, which continues the
# conversation. MAX_HANDOFFS bounds a run; past it the tools are gone and the agent answers itself.
HANDOFF_NOTE = "The conversation was handed off to you by {source}.{reason} Continue it and answer the person yourself."
NOT_RUN = "Not run: the conversation was handed off"
NO_MORE = "You cannot hand the conversation off again in this run: answer the person yourself."


def carried(messages: list) -> list:
    """What the next agent sees: the person's messages and the agents' replies, without tool calls and results."""
    return [{"role": m["role"], "content": m["content"]} for m in messages
            if m.get("role") == "user" or (m.get("role") == "assistant" and not m.get("tool_calls") and m.get("content"))]
'''

AGENT = r'''
# --- Agents --------------------------------------------------------------------------------------------------
# An Agent node is a loop of two nodes: the model node asks the model, which answers or asks for tool calls, and the
# tool node runs that round's calls. They run together unless the node turns that off. Without LLM_PROVIDER,
# call_agent() is an offline mock: it calls the tools the task names, then answers with the last result.
MAX_CALLS_PER_ROUND = 8
RESULT_CHARS = 8000  # a tool result goes back to the model shortened to this
STEP_CHARS = 2000  # ... and into the steps field shortened to this


def wave_cap(enabled: bool) -> int:
    """Calls of one round that run together. Off is one. Otherwise 4, or STUDIO_AGENT_PARALLEL_TOOLS when it is 1..8."""
    if not enabled:
        return 1
    raw = os.environ.get("STUDIO_AGENT_PARALLEL_TOOLS")
    if raw is None or not str(raw).strip():
        return 4
    try:
        n = int(str(raw).strip())
    except ValueError:
        return 4
    return n if 1 <= n <= 8 else 4
JSON_TYPES = {"string": str, "number": (int, float), "integer": int, "boolean": bool, "array": list, "object": dict}


def agent_task(messages: list) -> tuple:
    """The last user message and the tool results after it."""
    last = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=-1)
    return (messages[last].get("content") or "") if last >= 0 else "", [m for m in messages[last + 1:] if m.get("role") == "tool"]


def mock_agent(messages: list, tools: Optional[list], model: str) -> tuple:
    """Offline agent: with no tool result yet it calls every tool the task names (or the best match), then answers."""
    task, results = agent_task(messages)
    if tools and not results:
        words = set(re.findall(r"\w+", task.lower()))
        score = lambda t: len(words & set(re.findall(r"\w+", f"{t['name'].replace('_', ' ')} {t.get('description') or ''}".lower())))  # noqa: E731
        named = [t for t in tools if re.search(r"(?<!\w)" + re.escape(str(t.get("name") or "").lower()) + r"(?!\w)", task.lower())]
        picked = named if len(named) >= 2 else [max(tools, key=score)]
        calls = []
        for i, best in enumerate(picked, 1):
            params = best.get("parameters") or {}
            props, required = params.get("properties") or {}, set(params.get("required") or [])
            empty = {"number": 0, "integer": 0, "boolean": False, "array": [], "object": {}}
            text = lambda v: v.get("type", "string") == "string" or (isinstance(v.get("type"), list) and "string" in v["type"])  # noqa: E731

            def value(v: dict):  # the task text, the first enum value, or an object of text properties
                if v.get("enum"): return v["enum"][0]
                if text(v): return task
                if v.get("type") == "object" and v.get("properties"):
                    return {k: value(p or {}) for k, p in v["properties"].items() if text(p or {})}
                return empty.get(v.get("type"))
            args = {k: value(v or {}) for k, v in props.items() if k in required or (v or {}).get("type", "string") == "string"}
            if args.get("operation") in ("insert_row", "upsert_row") and isinstance(props.get("values"), dict):
                args["values"] = value(props["values"])  # a Dataset write tool: the mock writes the task text
            calls.append({"id": f"mock_call_{i}", "name": best["name"], "args": args})
        return "", calls
    said = (results[-1].get("content") or "") if results else (task.strip().splitlines() or [""])[-1]
    return f"[mock:{model}] Answer: {said[:200]}", []


def call_agent(messages: list, tools: Optional[list], model: str, slot=None) -> tuple:
    """One model call: (text, tool calls [{id, name, args}]). With tools None the model has to answer."""
    chosen, kwargs = resolve_model(None, slot)
    if chosen is None:
        return mock_agent(messages, tools, model)
    from langchain.chat_models import init_chat_model
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

    history = []
    for m in messages:
        if m["role"] == "assistant":
            calls = [{"id": c["id"], "name": c["name"], "args": c["args"] or {}} for c in m.get("tool_calls") or []]
            history.append(AIMessage(m["content"], tool_calls=calls))
        elif m["role"] == "tool":
            history.append(ToolMessage(m["content"], tool_call_id=m["tool_call_id"]))
        else:
            images = m.get("images") or []
            content = [{"type": "text", "text": m["content"]}] + images if images else m["content"]
            history.append(SystemMessage(m["content"]) if m["role"] == "system" else HumanMessage(content))
    llm = init_chat_model(model, model_provider=chosen, **kwargs)
    if tools:
        llm = llm.bind_tools([{"type": "function", "function": t} for t in tools])
    reply = llm.invoke(history)
    text = reply.content if isinstance(reply.content, str) else "".join(b.get("text", "") for b in reply.content if isinstance(b, dict))
    return text.strip(), [{"id": c.get("id") or f"call_{i}", "name": c["name"], "args": c.get("args") or {}} for i, c in enumerate(reply.tool_calls)]


def check_arguments(schema: dict, args: Any) -> Optional[str]:
    """Why the model's arguments do not fit the tool's parameters: required names and top-level JSON types."""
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
        if not isinstance(v, JSON_TYPES[want]) or (want in ("number", "integer") and isinstance(v, bool)):
            return f"argument {k} must be of type {want}"
    return None


def tool_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)


def shorten(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n] + f"… (shortened from {len(text)} characters)"
'''


class _PythonAgentMixin:
    def agent(self, g: _Graph, nid: str, cls: str, head: str) -> None:
        """An Agent node as the studio runs it: an entry node, the model node and the tool node in a loop, and
        an end node, with the conversation in its own state field."""
        d = g.nodes[nid].get("data") or {}; name, const, a = g.names[nid], g.names[nid].upper(), g.agents[nid]
        chat, model, tool, end = lit(a["chat"]), a["model"], a["tool"], a["exit"]
        tools = agents.specs(self.tool_spec_data(d))
        approval = [t.get("name") for t in d.get("tools") or [] if isinstance(t, dict) and t.get("approval")]
        who = _one_line(d.get("label") or nid)
        if d.get("system_prompt"): self.add(f"{const}_SYSTEM = {lit(d['system_prompt'])}")
        self.add(f"{const}_PROMPT = {lit(d.get('prompt') or '')}")
        self.add(f"# The tools the model may call: their names, what they do, and the JSON Schema of their arguments.")
        self.add(f"{const}_TOOLS = {lit(tools)}")
        if approval: self.add(f"{const}_NEEDS_APPROVAL = {lit(approval)}  # these ask a person first (interrupt)")
        for t in d.get("tools") or []:
            if isinstance(t, dict) and t.get("source") == "http":
                self.add(f"{self.http_key(const, t)}_URL = {lit(t.get('url') or '')}")
                self.add(f"{self.http_key(const, t)}_BODY = {lit(t.get('body') or '')}")
        hs = self.handoff_tools(g, nid) if "handoff" in a else []
        if hs:
            self.add(f"# Hand-offs: the transfer tools the model may call, and the agent each one leads to.")
            self.add(f"{const}_HANDOFF_TOOLS = {lit(self.handoff_specs(hs))}")
            self.add(f"{const}_HANDOFFS = {lit({h['name']: {'to': h['node'], 'label': h['label']} for h in hs})}")
        self.add(f"{const}_MAX_ROUNDS = {self.rounds(d)}")
        self.add(f"{const}_PARALLEL = {d.get('parallel_tool_calls') is not False}")
        self.add("")
        self.add("")
        self.add(f"def {name}(state: {cls}) -> dict:")
        self.add(f'    """{head}: starts the conversation in state[{chat}].')
        self.add("")
        self.add("    Then the model and the tools take turns, one node each:")
        self.add(f"    - {model}() asks the model, which answers or asks for tool calls;")
        self.add(f"    - {tool}() runs the waiting tool calls (route_{model}() and route_{tool}() pick the next node);")
        self.add(f"    - {end}() writes the answer.\"\"\"")
        receiver = nid in self.receivers(g)
        if receiver:
            self.add(f"    got = state.get({lit(self.HANDOFF_FIELD)}) or {{}}")
            self.add(f"    if got.get(\"to\") == {lit(name)}:  # handed off to this agent: the note, then the conversation so far")
            self.add("        reason = f\" Reason: {got['reason']}.\" if got.get(\"reason\") else \"\"")
            sys_ = f"render({const}_SYSTEM, state), " if d.get("system_prompt") else ""
            self.add(f"        system = \"\\n\\n\".join(x for x in ({sys_}HANDOFF_NOTE.format(source=got[\"from\"], reason=reason)) if x)")
            self.add(f"        messages = [{{\"role\": \"system\", \"content\": system}}] + got[\"messages\"] + [{{\"role\": \"user\", \"content\": render({const}_PROMPT, state)}}]")
            self.add(f"        return {{{chat}: {{\"messages\": messages, \"pending\": [], \"rounds\": 0, \"steps\": [], \"answer\": None}}, {lit(self.HANDOFF_FIELD)}: None}}")
        self.add("    messages = []")
        if d.get("system_prompt"): self.add(f"    messages.append({{\"role\": \"system\", \"content\": render({const}_SYSTEM, state)}})")
        if d.get("history_field"):
            self.add(f"    prompt = render({const}_PROMPT, state)")
            self.add(f"    for m in state.get({lit(d['history_field'])}) or []:  # the earlier turns of a chat")
            self.add("        if isinstance(m, dict) and m.get(\"role\") in (\"user\", \"assistant\") and isinstance(m.get(\"content\"), str):")
            self.add("            messages.append({\"role\": m[\"role\"], \"content\": m[\"content\"]})")
            self.add("    if len(messages) and messages[-1][\"role\"] == \"user\" and messages[-1][\"content\"].strip() in prompt:")
            self.add("        messages.pop()  # the current chat message, already in the prompt")
        files = attachments.field_of(d)
        if files: self.add(f"    messages.append({{\"role\": \"user\", \"content\": render({const}_PROMPT, state), \"files\": state.get({lit(files)}) or []}})")
        else: self.add(f"    messages.append({{\"role\": \"user\", \"content\": render({const}_PROMPT, state)}})")
        self.add(f"    return {{{chat}: {{\"messages\": messages, \"pending\": [], \"rounds\": 0, \"steps\": [], \"answer\": None}}}}")
        self.add("")
        self.add("")
        self.add(f"def {model}(state: {cls}) -> dict:")
        self.add(f'    """{_doc(who)}: one model call. After {const}_MAX_ROUNDS rounds the model gets no tools, so it has to answer."""')
        self.add(f"    chat = dict(state[{chat}])")
        self.add(f"    last = chat[\"rounds\"] >= {const}_MAX_ROUNDS")
        call = "call_agent_files" if attachments.field_of(d) else "call_agent"
        if hs:
            self.add(f"    can = state.get({lit(self.COUNT_FIELD)}, 0) < MAX_HANDOFFS")
            self.add("    if not can and not chat.get(\"no_more\"):  # the run's hand-offs are used up: say so once")
            self.add("        chat[\"messages\"] = [{\"role\": \"system\", \"content\": NO_MORE}] + chat[\"messages\"]")
            self.add("        chat[\"no_more\"] = True")
            self.add(f"    tools = {const}_TOOLS + ({const}_HANDOFF_TOOLS if can else [])")
            self.add(f"    text, calls = {call}(chat[\"messages\"], None if last else tools, {lit(d.get('model') or 'gpt-4o-mini')}{self.slot_tail(d, ('_llm_credential',), ('slot',))})")
        else:
            self.add(f"    text, calls = {call}(chat[\"messages\"], None if last else {const}_TOOLS, {lit(d.get('model') or 'gpt-4o-mini')}{self.slot_tail(d, ('_llm_credential',), ('slot',))})")
        self.add("    calls = [] if last else [{\"id\": str(c.get(\"id\") or f\"call_{i}\"), \"name\": str(c.get(\"name\") or \"\"), \"args\": c.get(\"args\")}")
        self.add("                             for i, c in enumerate(calls)]")
        self.add("    if not last:")
        self.add("        chat[\"rounds\"] += 1")
        self.add("    chat[\"messages\"] = chat[\"messages\"] + [{\"role\": \"assistant\", \"content\": text, **({\"tool_calls\": calls} if calls else {})}]")
        if hs:
            self.add(f"    first = next((c for c in calls if c[\"name\"] in {const}_HANDOFFS), None) if can else None")
            self.add("    if first is not None:  # the hand-off wins: the other calls of the round are answered, not run")
            self.add(f"        h = {const}_HANDOFFS[first[\"name\"]]")
            self.add("        for c in calls:")
            self.add("            said = f\"Handed off to {h['label']}\" if c is first else NOT_RUN")
            self.add("            chat[\"messages\"] = chat[\"messages\"] + [{\"role\": \"tool\", \"tool_call_id\": c[\"id\"], \"name\": c[\"name\"], \"content\": said}]")
            self.add("            if c is not first:")
            self.add("                chat[\"steps\"] = chat[\"steps\"] + [{\"tool\": c[\"name\"], \"args\": c[\"args\"], \"result\": NOT_RUN, \"status\": \"not_run\", \"ms\": 0}]")
            self.add("        reason = str((first[\"args\"] if isinstance(first[\"args\"], dict) else {}).get(\"reason\") or \"\")[:500]")
            self.add("        chat[\"pending\"], chat[\"handoff\"] = [], {\"to\": h[\"to\"], \"reason\": reason}")
            self.add(f"        return {{{chat}: chat}}")
        self.add("    chat[\"pending\"] = calls[:MAX_CALLS_PER_ROUND]")
        self.add("    for c in calls[MAX_CALLS_PER_ROUND:]:  # every call needs an answer, but these never run")
        self.add("        why = f\"Refused: at most {MAX_CALLS_PER_ROUND} tool calls per round\"")
        self.add("        chat[\"messages\"] = chat[\"messages\"] + [{\"role\": \"tool\", \"tool_call_id\": c[\"id\"], \"name\": c[\"name\"], \"content\": why}]")
        self.add("        chat[\"steps\"] = chat[\"steps\"] + [{\"tool\": c[\"name\"], \"args\": c[\"args\"], \"result\": why, \"status\": \"refused\", \"ms\": 0}]")
        self.add("    if not calls:")
        self.add("        chat[\"answer\"] = text")
        self.add(f"    return {{{chat}: chat}}")
        self.add("")
        self.add("")
        self.add(f"def route_{model}(state: {cls}) -> str:")
        if hs:
            self.add("    \"\"\"After a model call: \"handoff\" when it handed off, \"tool\" while tool calls wait, else \"done\".\"\"\"")
            self.add(f"    if state[{chat}].get(\"handoff\"):")
            self.add("        return \"handoff\"")
        else:
            self.add("    \"\"\"After a model call: \"tool\" while tool calls wait, else \"done\".\"\"\"")
        self.add(f"    return \"tool\" if state[{chat}][\"pending\"] else \"done\"")
        if hs:
            hn = a["handoff"]
            self.add("")
            self.add("")
            self.add(f"def {hn}(state: {cls}) -> dict:")
            self.add(f'    """{_doc(who)} hands off: the conversation so far goes to the next agent, and this one ends without answering."""')
            self.add(f"    chat = state[{chat}]")
            self.add(f"    handoff = {{\"from\": {lit(who)}, \"to\": chat[\"handoff\"][\"to\"], \"reason\": chat[\"handoff\"][\"reason\"], \"messages\": carried(chat[\"messages\"])}}")
            self.add(f"    return {{{chat}: None, {lit(self.HANDOFF_FIELD)}: handoff, {lit(self.COUNT_FIELD)}: state.get({lit(self.COUNT_FIELD)}, 0) + 1}}")
            self.add("")
            self.add("")
            self.add(f"def route_{hn}(state: {cls}) -> str:")
            self.add("    \"\"\"The agent the hand-off goes to.\"\"\"")
            self.add(f"    return state[{lit(self.HANDOFF_FIELD)}][\"to\"]")
        self.agent_calls(d, name, const, cls)
        self.add("")
        self.add("")
        self.add(f"def {tool}(state: {cls}{', config: RunnableConfig' if self.dataset_writes(d) else ''}) -> dict:")
        self.add(f'    """{_doc(who)}: runs the tool calls waiting from the model and gives the results back, in the model\'s order.')
        self.add(f"    With {const}_PARALLEL on, up to wave_cap() calls run together. A failure becomes that call's result;")
        self.add("    the others still finish.")
        if approval:
            self.add(f"    A tool in {const}_NEEDS_APPROVAL runs on its own and asks first with interrupt(): \"approved\" runs the call;")
            self.add("    any other answer rejects it, and the model is told why. On resume the node runs again from the top.")
        if (d.get("approval") or {}).get("channel") or d.get("deadline"):
            self.add("    In Superstep the approval can also go to a channel and have a deadline; that is not part of LangGraph.")
        if approval_policy.mode(d) != "off":
            self.add("    In Superstep a model can review the request first (AI review); suggest mode still asks, and auto mode may answer.")
        self.add('    """')
        self.add(f"    chat = dict(state[{chat}])")
        self.add("    pending = list(chat[\"pending\"])")
        self.add(f"    n = min(wave_cap({const}_PARALLEL), len(pending))")
        if approval:
            self.add("    for i, call in enumerate(pending[:n]):")
            self.add(f"        if call[\"name\"] in {const}_NEEDS_APPROVAL:")
            self.add("            n = 1 if i == 0 else i")
            self.add("            break")
        self.add("    batch, chat[\"pending\"] = pending[:n], pending[n:]")
        dataset_tools = [tool["name"] for tool in d.get("tools") or [] if isinstance(tool, dict) and tool.get("source") == "dataset"]
        storage_tools = [tool["name"] for tool in d.get("tools") or [] if isinstance(tool, dict) and tool.get("source") == "storage"]
        writes = self.dataset_writes(d)
        if writes:
            self.add("    step_id = dataset_operation_id(config)  # one receipt per model call: this step plus the call id")
        self.add("    def one(call: dict) -> tuple:")
        if dataset_tools:
            self.add(f"        dataset = call[\"name\"] in {lit(dataset_tools)}")
            self.add("        count = None")
        self.add(f"        spec = next((t for t in {const}_TOOLS if t[\"name\"] == call[\"name\"]), None)")
        self.add("        problem = None if spec is None else check_arguments(spec[\"parameters\"], call[\"args\"])")
        if approval:
            self.add("        answer = None")
            self.add(f"        if spec is not None and problem is None and call[\"name\"] in {const}_NEEDS_APPROVAL:")
            self.add(f"            question = ({lit(who + ' wants to call ')} + call[\"name\"] + \" with these arguments:\\n\"")
            self.add("                        + json.dumps(call[\"args\"], ensure_ascii=False, indent=2)")
            self.add("                        + \"\\nApprove to run it, or reject it. A text reply rejects it and tells the model why.\")")
            if self.approval_extra(d):
                self.approval_answer(name, d, "question", "question", "            ", wrap=True)
            else:
                self.add(f"            answer = str(interrupt({{\"node\": {lit(name)}, \"question\": question}}))")
        self.add("        started = time.perf_counter()")
        self.add("        if spec is None:")
        self.add(f"            status, result = \"error\", f\"Unknown tool {{call['name']}}: use one of {{', '.join(sorted(t['name'] for t in {const}_TOOLS))}}\"")
        self.add("        elif problem:")
        self.add("            status, result = \"error\", f\"Invalid arguments for {call['name']}: {problem}\"")
        if approval:
            self.add("        elif answer is not None and answer.strip().lower() != \"approved\":")
            self.add("            comment = \"\" if answer.strip().lower() == \"rejected\" else answer.strip()")
            self.add("            status, result = \"rejected\", \"Rejected by a reviewer\" + (f\": {comment}\" if comment else \"\")")
        self.add("        else:")
        self.add("            try:")
        if dataset_tools:
            if writes:
                self.add("                operation_id = hashlib.sha256((step_id + \"#\" + str(call[\"id\"])).encode()).hexdigest()")
                self.add(f"                value = call_{name}_tool(call[\"name\"], call[\"args\"], state, operation_id)")
            else:
                self.add(f"                value = call_{name}_tool(call[\"name\"], call[\"args\"], state)")
            self.add("                count = (len(value[\"rows\"]) if \"rows\" in value else 1) if dataset else None")
            self.add("                status, result = \"ok\", tool_text(value)")
        else:
            self.add(f"                status, result = \"ok\", tool_text(call_{name}_tool(call[\"name\"], call[\"args\"], state))")
        self.add("            except Exception as error:  # the model hears about the failure and can try something else")
        self.add("                if type(error).__name__ in (\"GraphInterrupt\", \"GraphBubbleUp\"):")
        self.add("                    raise  # browser approval pauses the run; it is not a failed tool call")
        self.add("                status, result = \"error\", f\"The tool failed: {error}\"")
        self.add("        step = {\"tool\": call[\"name\"], \"args\": call[\"args\"], \"result\": shorten(result, STEP_CHARS), \"status\": status,")
        self.add("                \"ms\": round((time.perf_counter() - started) * 1000, 2)}")
        if storage_tools:
            self.add(f"        if call[\"name\"] in {lit(storage_tools)} and isinstance(step[\"args\"], dict):")
            self.add("            step[\"args\"] = {k: v for k, v in step[\"args\"].items() if k != \"content\"}")
        if dataset_tools:
            self.add("        if dataset:")
            if writes:
                self.add("            operation = call[\"args\"].get(\"operation\") if isinstance(call[\"args\"], dict) else None")
                self.add("            step.update(args={}, result=\"\", dataset={\"count\": count, **({\"operation\": operation} if operation in (\"insert_row\", \"upsert_row\") else {})})")
            else:
                self.add("            step.update(args={}, result=\"\", dataset={\"count\": count})")
        if approval:
            self.add("        if answer is not None:")
            self.add("            step[\"approval\"] = \"rejected\" if status == \"rejected\" else \"approved\"")
        self.add("        return ({\"role\": \"tool\", \"tool_call_id\": call[\"id\"], \"name\": call[\"name\"], \"content\": shorten(result, RESULT_CHARS)}, step)")
        self.add("    if n <= 1:")
        self.add("        pairs = [one(batch[0])]")
        self.add("    else:")
        self.add("        from concurrent.futures import ThreadPoolExecutor")
        self.add("        with ThreadPoolExecutor(max_workers=n) as pool:")
        self.add("            pairs = list(pool.map(one, batch))  # map keeps the model's order")
        self.add("    for message, step in pairs:")
        self.add("        chat[\"messages\"] = chat[\"messages\"] + [message]")
        self.add("        chat[\"steps\"] = chat[\"steps\"] + [step]")
        self.add(f"    return {{{chat}: chat}}")
        self.add("")
        self.add("")
        self.add(f"def route_{tool}(state: {cls}) -> str:")
        self.add("    \"\"\"After a batch of tool calls: another batch if any remain, else back to the model.\"\"\"")
        self.add(f"    return \"tool\" if state[{chat}][\"pending\"] else \"model\"")
        self.add("")
        self.add("")
        self.add(f"def {end}(state: {cls}) -> dict:")
        self.add(f'    """{_doc(who)}: the model\'s answer into the state, and the conversation cleared."""')
        self.add(f"    chat = state[{chat}]")
        out = [f"{lit(d.get('output_field') or '')}: chat[\"answer\"] or \"\""]
        if d.get("steps_field"): out.append(f"{lit(d['steps_field'])}: chat[\"steps\"]")
        self.add(f"    return {{{', '.join(out)}, {chat}: None}}")

    def browser_expr(self, info: dict, data: dict, args_expr: str) -> str:
        tool = data.get("tool") or ""
        binding = export_binding(data.get("url_binding"))
        target = data.get("target") if isinstance(data.get("target"), dict) else None
        targets = data.get("targets") if isinstance(data.get("targets"), dict) else None
        prepared = f"browser_prepare({lit(tool)}, {args_expr}, {lit(target)}, {lit(targets)}, state)"
        bound = f"bind_browser_url({lit(binding)}, {prepared}, state)"
        return f"browser_call({lit(info.get('alias') or '')}, {lit(tool)}, {bound}, state)"

    @staticmethod
    def dataset_writes(d: dict) -> bool:
        """Whether an Agent node has a Dataset tool that may insert or upsert rows."""
        return any(isinstance(t, dict) and t.get("source") == "dataset"
                   and dataset_nodes.agent_writes(dataset_nodes.agent_binding(t)) for t in d.get("tools") or [])

    def agent_calls(self, d: dict, name: str, const: str, cls: str) -> None:
        """call_<agent>_tool(): what each of the Agent node's tools does."""
        self.add("")
        self.add("")
        self.add(f"def call_{name}_tool(name: str, args: dict, state: {cls}{', operation_id: str | None = None' if self.dataset_writes(d) else ''}) -> Any:")
        self.add("    \"\"\"Runs the tool the model asked for with the model's arguments.\"\"\"")
        for t in d.get("tools") or []:
            if not isinstance(t, dict): continue
            src, tname = t.get("source"), t.get("name") or ""
            self.add(f"    if name == {lit(tname)}:")
            if src == "builtin":
                fn = t.get("function") or ""
                if fn in self.extra: self.add(f"        return {fn}({{**state, **args}})  # the arguments over the state, as in the studio")
                else:
                    self.add(f"        # TODO: the function {lit(fn)} is not registered on this server any more.")
                    self.add(f"        raise LookupError({lit(f'tool {tname}: the function {fn} is not registered on the Superstep server any more: add it to this file')})")
            elif src == "dataset":
                binding = dataset_nodes.agent_binding(t)
                head = f"dataset_agent({lit(t.get('dataset_id'))}, {lit(t.get('fields') or [])}, {lit(t.get('filter_ops') or {})}, {lit(t.get('limit', 10))}, args"
                if dataset_nodes.agent_writes(binding) or "aggregate_rows" in binding["operations"]:
                    writes = {key: binding[key] for key in ("operations", "write_fields", "key") if key in binding}
                    self.add(f"        return {head}, {lit(writes)}{', operation_id' if self.dataset_writes(d) else ''})")
                else:
                    self.add(f"        return {head})")
            elif src == "storage":
                ops = list(t.get("operations") or ["list_files", "read_file"])
                self.add(f"        return storage_agent({lit(self.storage_prefix(t))}, {lit(ops)}, args, {lit(name + ':' + tname)})")
            elif src == "knowledge":
                self.add(f"        return retrieve({lit(self.kb_prefix(t))}, str(args.get(\"query\") or \"\"), top_k={_number(t.get('top_k'), int) or 4})")
            elif src == "mcp":
                info = t.get("_browser_export")
                if isinstance(info, dict):
                    self.add(f"        return {self.browser_expr(info, t, 'args')}")
                else:
                    call = "managed_operation" if t.get("_managed_export") else "call_mcp_tool"
                    self.add(f"        return {self.mcp_call(t, call, lit(t.get('tool') or ''), 'args')}")
            elif src == "workflow":
                ref = t.get("workflow_id") or ""; inputs, outputs = agents.field_list(t.get("inputs")), agents.field_list(t.get("outputs"))
                if ref in self.built:
                    child, build = self.built[ref][0], self.built[ref][1]
                    self.add(f"        # the workflow \"{_doc(child.title)}\" as its own graph (in the studio: a child run). Inside this graph's run,")
                    self.add("        # a question for a person in it pauses this graph too.")
                    self.add(f"        final = {build}().invoke({{k: args[k] for k in {lit(inputs)} if k in args}})")
                    self.add(f"        return {{k: final.get(k) for k in {lit(outputs)}}}")
                else:
                    self.add(f"        # TODO: the workflow {lit(ref)} was not found (deleted, or not shared with you).")
                    self.add(f"        raise LookupError({lit(f'tool {tname}: the workflow {ref} was not found when this file was exported (deleted, or not shared with you)')})")
            elif src == "http":
                method, url, body = (t.get("method") or "GET").upper(), t.get("url") or "", t.get("body") or ""
                key = self.http_key(const, t)
                self.add(f"        values = {{**state, \"args\": args}}  # the templates read the arguments as {{{{state.args.<name>}}}}")
                self.add(f"        url, body = render({key}_URL, values), render({key}_BODY, values)")
                uses_args = "args" in {r.field for r in refs(url) + refs(body)}
                query = method == "GET" and not uses_args
                if not body and method in ("POST", "PUT", "PATCH"):
                    self.add("        body = json.dumps(args, ensure_ascii=False)  # no body template: the arguments as JSON")
                if query: self.add("        query = {k: tool_text(v) for k, v in args.items()}  # the URL does not use the arguments")
                self.add(f"        return http_request({lit(name + ':' + tname)}, {lit(method)}, url, body{', query' if query else ''})")
            else:
                self.add(f"        raise ValueError({lit(f'unknown tool source {src!r}')})")
        self.add("    raise ValueError(f\"unknown tool {name}\")")

