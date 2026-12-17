"""Python export code generation for standard graph nodes."""
from __future__ import annotations
from . import approval_policy, attachments, foreach
from .export_common import TITLES, Graph as _Graph, camel as _camel, number as _number, one_line as _one_line
from .python_export_templates import _doc, _indent_code, lit


class _PythonNodesMixin:
    def slot_tail(self, d: dict, attrs: tuple, keywords: tuple) -> str:
        """`, slot="LLM_CRED_1"` for the credentials this node has. Empty when it has none, so the call stays as before."""
        parts = []
        for attr, kw in zip(attrs, keywords):
            slot = self.llm_slot(str(d.get(attr) or ""))
            if slot: parts.append(f"{kw}={lit(slot)}")
        return (", " + ", ".join(parts)) if parts else ""

    def mcp_call(self, data: dict, call: str, tool_expr: str, args_expr: str) -> str:
        """A managed adapter passes its prefix and name. The placeholder keeps the two-argument call."""
        managed = data.get("_managed_export")
        if call != "managed_operation":
            return f"call_mcp_tool({lit(self.mcp_prefix(data))}, {tool_expr}, {args_expr})"
        if not isinstance(managed, str):
            return f"managed_operation({tool_expr}, {args_expr})"
        return f"managed_operation({tool_expr}, {args_expr}, {lit(self.managed_prefix(data))}, {lit(managed)})"

    def approval_answer(self, name: str, d: dict, question_expr: str, prompt_expr: str, pad: str, wrap: bool = False) -> None:
        """Build `request` and set `answer`. Review runs before interrupt, so a rule reject never asks."""
        approval = d.get("approval") if isinstance(d.get("approval"), dict) else {}
        kind = str(approval.get("channel") or "").strip().lower()
        policy = d.get("_approval_policy") if isinstance(d.get("_approval_policy"), dict) else None
        deadline = d.get("_deadline") if isinstance(d.get("_deadline"), dict) else None
        judge = self.llm_slot(str(d.get("_judge_credential") or ""))
        self.add(f"{pad}request = {{\"node\": {lit(name)}, \"question\": {question_expr}, \"prompt\": {prompt_expr}}}")
        if wrap:  # an Agent tool call: the model named the tool and the arguments
            self.add(f"{pad}request[\"tool\"] = call[\"name\"]")
            self.add(f"{pad}request[\"args\"] = call[\"args\"] if isinstance(call[\"args\"], dict) else {{}}")
        else:
            self.add(f"{pad}request[\"state\"] = state")
        if kind: self.add(f"{pad}request[\"channel\"] = {lit(kind)}")
        if deadline: self.add(f"{pad}request[\"deadline\"] = {lit(deadline)}")
        if policy: self.add(f"{pad}request[\"policy\"] = {lit(policy)}")
        if judge: self.add(f"{pad}request[\"judge_slot\"] = {lit(judge)}")
        if policy:
            self.add(f"{pad}reviewed = review_approval(request)")
            self.add(f"{pad}answer = reviewed if reviewed is not None else {'str(interrupt(request))' if wrap else 'interrupt(request)'}")
        else:
            self.add(f"{pad}answer = {'str(interrupt(request))' if wrap else 'interrupt(request)'}")


    def node(self, g: _Graph, nid: str, cls: str) -> None:
        n = g.nodes[nid]; t, d = n["type"], n.get("data") or {}
        name, label = g.names[nid], _doc(d.get("label") or nid)
        const = name.upper()
        head = f'{TITLES.get(t, _camel(t))} node "{label}" (id: {_doc(nid)})'
        out = d.get("output_field")
        ret = (lambda expr: f"    return {{{lit(out)}: {expr}}}") if out else (lambda expr: f"    {expr}\n    return {{}}")
        self.add("")
        self.add("")
        if t == "llm":
            self.add(f"{const}_PROMPT = {lit(d.get('prompt') or '')}")
            self.add("")
            self.add("")
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}."""')
            self.add(f"    prompt = render({const}_PROMPT, state)")
            files = attachments.field_of(d)
            sf = d.get("storage_file") if isinstance(d.get("storage_file"), dict) else None
            fb = d.get("fallback") if isinstance(d.get("fallback"), dict) else None  # only the model name: never its credential
            model = lit(d.get("model") or "gpt-4o-mini")
            if sf is not None:
                sf_src = sf.get("source") or "file"
                sf_ref = self.storage_file_var(sf) if sf_src == "file" else str(sf.get("field") or "")
                self.add(f"    storage_doc = storage_read_attachment({lit(self.storage_prefix(sf))}, {lit(sf_src)}, state, {lit(sf_ref)})")
                base_files = f"list(state.get({lit(files)}) or [])" if files else "[]"
                self.add(f"    attached = {base_files} + ([storage_doc] if storage_doc is not None else [])")
                if fb:
                    expr = f"call_llm_files_fallback(prompt, {model}, {lit(str(fb.get('model') or '').strip())}, attached{self.slot_tail(d, ('_llm_credential', '_fallback_credential'), ('slot', 'fallback_slot'))})"
                else:
                    expr = f"call_llm_files(prompt, {model}, attached{self.slot_tail(d, ('_llm_credential',), ('slot',))})"
            elif fb and files:
                expr = f"call_llm_files_fallback(prompt, {model}, {lit(str(fb.get('model') or '').strip())}, state.get({lit(files)}){self.slot_tail(d, ('_llm_credential', '_fallback_credential'), ('slot', 'fallback_slot'))})"
            elif files:
                expr = f"call_llm_files(prompt, {model}, state.get({lit(files)}){self.slot_tail(d, ('_llm_credential',), ('slot',))})"
            elif fb:
                expr = f"call_llm_fallback(prompt, {model}, {lit(str(fb.get('model') or '').strip())}{self.slot_tail(d, ('_llm_credential', '_fallback_credential'), ('slot', 'fallback_slot'))})"
            else:
                expr = f"call_llm(prompt, {model}{self.slot_tail(d, ('_llm_credential',), ('slot',))})"
            self.add(ret(expr))
        elif t == "human":
            self.add(f"{const}_PROMPT = {lit(d.get('prompt') or '')}")
            self.add("")
            self.add("")
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}.')
            self.add("")
            self.add("    interrupt() pauses the run and hands the question to the caller (see main()). The caller resumes it")
            self.add("    with Command(resume=answer): the node then runs again from the top and interrupt() returns the answer.")
            extra = []
            if (d.get("approval") or {}).get("channel"): extra.append(f"also asks on {str(d['approval']['channel']).title()}")
            if d.get("deadline"): extra.append("has a deadline with reminders")
            if approval_policy.mode(d) != "off": extra.append("has AI review of the request")
            if extra: self.add(f"    In Superstep this node {' and '.join(extra)}; that is not part of LangGraph.")
            self.add('    """')
            if self.approval_extra(d):
                self.approval_answer(name, d, f"render({const}_PROMPT, state)", f"render({const}_PROMPT, state)", "    ")
            else:
                self.add(f"    answer = interrupt({{\"node\": {lit(name)}, \"question\": render({const}_PROMPT, state)}})")
            self.add(ret("answer"))
        elif t == "condition":
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}: changes nothing. The routing is route_{name}(), on the edges after it.')
            self.add("    In hand-written LangGraph the router often sits on the node before, without a node of its own.\"\"\"")
            self.add("    return {}")
            self.router(g, nid, cls)
        elif t == "join":
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}: runs once, after every branch that leads here has finished (see build_graph)."""')
            self.add("    return {}")
        elif t == "foreach":
            self.foreach(g, nid, cls, head)
        elif t == "decision":
            self.decision(g, nid, cls, head)
        elif t == "agent":
            self.agent(g, nid, cls, head)
        elif t == "tool":
            self.tool(g, nid, cls, head, ret)
        elif t == "dataset":
            operation = d.get("operation")
            write = operation in {"insert_row", "upsert_row", "delete_row"}
            config = ", config: RunnableConfig" if write else ""
            key = ", dataset_operation_id(config)" if write else ""
            self.add(f"{const}_ARGUMENTS = {lit(d.get('arguments') or {})}")
            self.add("")
            self.add(f"def {name}(state: {cls}{config}) -> dict:")
            self.add(f'    """{head}: run a typed operation against the configured dataset."""')
            self.add(ret(f"dataset_call({lit(d.get('dataset_id'))}, {lit(operation)}, {lit(d.get('fields') or [])}, render_args({const}_ARGUMENTS, state){key})"))
        elif t == "storage":
            op = d.get("operation") or "read_file"
            prefix = self.storage_prefix(d)
            if op == "read_file":
                src = d.get("source") or "file"
                self.add(f"def {name}(state: {cls}) -> dict:")
                self.add(f'    """{head}: read UTF-8 text from a Private Storage file."""')
                if src == "file":
                    fvar = self.storage_file_var(d)
                    self.add(ret(f'storage_call({lit(prefix)}, "read_file", {{}}, file_env={lit(fvar)})'))
                else:
                    fld = str(d.get("field") or "")
                    self.add(ret(f'storage_call({lit(prefix)}, "read_file", {{"file_id": state.get({lit(fld)})}})'))
            elif op == "write_file":
                raw_content = d.get("content")
                is_struct = isinstance(raw_content, (dict, list))
                self.add(f"{const}_FILENAME = {lit(str(d.get('filename') or ''))}")
                self.add(f"{const}_CONTENT = {lit(raw_content if is_struct else str(raw_content or ''))}")
                self.add("")
                self.add("")
                self.add(f"def {name}(state: {cls}) -> dict:")
                self.add(f'    """{head}: write a UTF-8 file to Private Storage."""')
                content_expr = f"render_args({const}_CONTENT, state)" if is_struct else f"render({const}_CONTENT, state)"
                self.add(ret(f'storage_call({lit(prefix)}, "write_file", {{"filename": render({const}_FILENAME, state), "content": {content_expr}}}, node_key={lit(name)})'))
            else:
                limit = _number(d.get("limit"), int) or 20
                self.add(f"{const}_QUERY = {lit(str(d.get('query') or ''))}")
                self.add("")
                self.add("")
                self.add(f"def {name}(state: {cls}) -> dict:")
                self.add(f'    """{head}: list files in a Private Storage collection."""')
                self.add(ret(f'storage_call({lit(prefix)}, "list_files", {{"query": render({const}_QUERY, state), "limit": {limit}}})'))
        elif t == "retriever":
            self.add(f"{const}_QUERY = {lit(d.get('query') or '')}")
            self.add("")
            self.add("")
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}: the chunks of a knowledge base that best match the query (see retrieve)."""')
            self.add(ret(f"retrieve({lit(self.kb_prefix(d))}, render({const}_QUERY, state), top_k={_number(d.get('top_k'), int) or 4})"))
        elif t == "mcp":
            info = d.get("_browser_export")
            if isinstance(info, dict):
                self.add(f"{const}_ARGUMENTS = {lit(d.get('arguments') or {})}")
                self.add("")
                self.add("")
                self.add(f"def {name}(state: {cls}) -> dict:")
                self.add(f'    """{head}: browser tool {lit(_doc(d.get("tool")))} (see browser_call)."""')
                self.add(ret(self.browser_expr(info, d, f"render_args({const}_ARGUMENTS, state)")))
            else:
                call = "managed_operation" if d.get("_managed_export") else "call_mcp_tool"
                self.add(f"{const}_ARGUMENTS = {lit(d.get('arguments') or {})}")
                self.add("")
                self.add("")
                self.add(f"def {name}(state: {cls}) -> dict:")
                self.add(f'    """{head}: MCP tool {lit(_doc(d.get("tool")))} (see {call})."""')
                if d.get("_managed_export") is True: self.add("    # TODO: implement this managed step; the placeholder raises until replaced.")
                self.add(ret(self.mcp_call(d, call, lit(d.get("tool") or ""), f"render_args({const}_ARGUMENTS, state)")))
        elif t == "email":
            self.email(g, nid, cls, head)
        elif t == "subgraph":
            ref = g.refs.get(nid) or ""
            build = self.built[ref][1] if ref in self.built else None
            self.add(f"# {head}: the workflow \"{_doc(self.built[ref][0].title) if build else ref}\" runs as a subgraph.")
            self.add(f"# build_graph() adds {build or 'it'}() as the node: a compiled graph can be a node of another graph.")
            if build is None:
                self.add(f"def {name}(state: {cls}) -> dict:")
                self.add(f'    """{head}: TODO: the workflow {_doc(ref)} was not found when this file was exported."""')
                self.add(f"    raise LookupError({lit(f'{head}: the subgraph workflow {ref} was not found when this file was exported (deleted, or not shared with you)')})")
        else:  # subgraph_exit or an unknown type: a pass-through
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}."""')
            self.add("    return {}")
        if (names := self.inputs(g, nid)):
            fields = {f["name"]: f for f in self.all_fields(g)}
            self.add("")
            self.add("")
            self.add(f"# {_camel(name)}Input: the only fields {name}() sees (input_schema in build_graph).")
            self.add(f"{_camel(name)}Input = TypedDict({lit(_camel(name) + 'Input')}, "
                     f"{{{', '.join(f'{lit(x)}: {self.ann(fields[x])}' for x in names)}}}, total=False)")

    def router(self, g: _Graph, nid: str, cls: str) -> None:
        d = g.nodes[nid].get("data") or {}; fld = (d.get("field") or "").strip()
        labels = [e.get("label") for e in g.out(nid)]
        default = d.get("default") or ("default" if "default" in labels else None)
        self.add("")
        self.add("")
        self.add(f"def route_{g.names[nid]}(state: {cls}) -> str:")
        self.add(f'    """The branch to take after "{_doc(d.get("label") or nid)}": the edge label that state[{lit(fld)}] names."""')
        self.add(f"    value = state_path(state, {lit(fld)})" if "." in fld else f"    value = state.get({lit(fld)})")
        self.add('    value = ("" if value is None else str(value).lower() if isinstance(value, bool) else str(value)).strip()')
        self.add(f"    label = pick_branch(value, {lit(labels)})")
        if default and default in labels:
            self.add(f"    return {lit(default)} if label is None else label")
        else:
            self.add("    if label is None:")
            msg = lit(f"{_one_line(d.get('label') or nid)}: no edge label matches (and no default) ")
            self.add(f"        raise ValueError({msg} + repr(value[:100]))")
            self.add("    return label")

    def foreach(self, g: _Graph, nid: str, cls: str, head: str) -> None:
        d = g.nodes[nid].get("data") or {}; name, cur = g.names[nid], g.cursors[nid]
        src, item, idx = d.get("items_field") or "", d.get("item_field") or "", d.get("index_field")
        cap = foreach.max_items(d)
        self.add(f"def {name}(state: {cls}) -> dict:")
        self.add(f'    """{head}: one item of state[{lit(src)}] per visit, in order.')
        self.add("")
        self.add("    The \"each\" edge leads into the loop body, which comes back here; after the last item the \"done\" edge")
        self.add(f"    leaves the loop. The position is kept in state[{lit(cur)}].\"\"\"")
        self.add(f"    items = state.get({lit(src)}) or []")
        self.add(f"    if not isinstance(items, list) or len(items) > {cap}:")
        msg = lit(f"{_one_line(d.get('label') or nid)}: state[{lit(src)}] must be a list of at most {cap} items")
        self.add(f"        raise ValueError({msg})")
        self.add(f"    position = state.get({lit(cur)}) or 0")
        self.add("    if position >= len(items):")
        self.add(f"        return {{{lit(cur)}: 0}}  # finished: back to 0, so an enclosing loop starts the list again")
        upd = f"{lit(cur)}: position + 1, {lit(item)}: items[position]" + (f", {lit(idx)}: position" if idx else "")
        self.add(f"    return {{{upd}}}")
        self.add("")
        self.add("")
        self.add(f"def route_{name}(state: {cls}) -> str:")
        self.add(f"    return \"each\" if state.get({lit(cur)}) else \"done\"")

    def decision(self, g: _Graph, nid: str, cls: str, head: str) -> None:
        d = g.nodes[nid].get("data") or {}; name, const = g.names[nid], g.names[nid].upper()
        qs = self.questions(d)
        self.add(f"{const}_TEXT = {lit(d.get('text') or '')}")
        self.add(f"{const}_QUESTIONS = {lit(qs)}")
        self.add("")
        self.add("")
        self.add(f"def {name}(state: {cls}) -> dict:")
        self.add(f'    """{head}: answers each question about the text (see decide)."""')
        self.add(f"    text = str(render_args({const}_TEXT, state))")
        self.add("    update = {}")
        self.add("    answers = {}")
        self.add(f"    for question in {const}_QUESTIONS:")
        self.add("        instructions = render(question[\"instructions\"], state)")
        slot = self.slot_tail(d, ("_llm_credential",), ("slot",))
        self.add(f"        answer = decide(text, {{**question, \"instructions\": instructions}}{slot})")
        self.add("        answers[question[\"id\"]] = {\"type\": question[\"type\"], question[\"type\"]: answer}")
        self.add("        if question.get(\"field\"):")
        self.add("            update[question[\"field\"]] = answer")
        if d.get("output_field"): self.add(f"    update[{lit(d['output_field'])}] = answers")
        self.add("    return update")

    def tool(self, g: _Graph, nid: str, cls: str, head: str, ret) -> None:
        d = g.nodes[nid].get("data") or {}; name, const = g.names[nid], g.names[nid].upper()
        mode = d.get("mode") or "function"
        if mode == "http":
            self.add(f"{const}_URL = {lit(d.get('url') or '')}")
            self.add(f"{const}_BODY = {lit(d.get('body') or '')}")
            self.add("")
            self.add("")
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}: an HTTP request; the JSON reply (or the text) is the result.')
            self.add("    The studio only calls public addresses and never follows redirects.\"\"\"")
            self.add(f"    result = http_request({lit(nid)}, {lit(d.get('method') or 'GET')}, render({const}_URL, state), render({const}_BODY, state))")
            self.add(ret("result"))
        elif mode == "code" and (d.get("language") or "python") != "python":
            lang = str(d.get("language")) # : another language cannot be pasted into a Python file
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}: written in {lang} on the canvas, which this Python file cannot run."""')
            self.add(f"    raise NotImplementedError({lit(f'{head} is {lang} code; port it to Python to run it here')})")
        elif mode == "code":
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}: the node\'s Python code as written on the canvas; main(state) gives the result.')
            self.add("    In the studio it runs in a sandbox without network access; here it runs in this process.\"\"\"")
            for ln in _indent_code(d.get("code") or "def main(state):\n    return None\n"): self.add(ln)
            self.add("")
            self.add(ret("main(dict(state))"))
        else:
            fn = d.get("function") or ""
            self.add(f"def {name}(state: {cls}) -> dict:")
            self.add(f'    """{head}: the Python function {fn}(state)."""')
            if fn in self.extra: self.add(ret(f"{fn}(state)"))
            else:
                self.add(f"    # TODO: the function {lit(fn)} is not registered on this server any more.")
                self.add(f"    raise LookupError({lit(f'{head}: the function {fn} is not registered on the Superstep server any more: add it to this file')})")

    def email(self, g: _Graph, nid: str, cls: str, head: str) -> None:
        d = g.nodes[nid].get("data") or {}; name, const = g.names[nid], g.names[nid].upper()
        self.add(f"{const}_SUBJECT = {lit(d.get('subject') or '')}")
        self.add(f"{const}_BODY = {lit(d.get('body') or '')}")
        self.add("")
        self.add("")
        self.add(f"def {name}(state: {cls}) -> dict:")
        self.add(f'    """{head}: builds the message from the state (see send_email)."""')
        self.add("    message = {")
        for k in ("to", "cc", "bcc"):
            self.add(f"        {lit(k)}: addresses(render_args({lit(d[k])}, state)),"
                     if d.get(k) else f"        {lit(k)}: [],")
        self.add(f"        \"subject\": \" \".join(render({const}_SUBJECT, state).split()),")
        self.add(f"        \"body\": render({const}_BODY, state),")
        self.add(f"        \"node\": {lit(name)},")
        self.add(f"        \"sends\": {bool(d.get('_email_sends'))},  # an SMTP credential in the studio (not exported): a real send")
        self.add("    }")
        out = d.get("output_field")
        if out: self.add(f"    return {{{lit(out)}: send_email(message)}}")
        else:
            self.add("    send_email(message)")
            self.add("    return {}")

