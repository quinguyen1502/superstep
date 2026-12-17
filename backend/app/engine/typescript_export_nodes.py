"""TypeScript export code generation for standard graph nodes."""
from __future__ import annotations
from . import approval_policy, attachments, foreach
from .export_common import TITLES, Graph, camel, number, one_line
from .typescript_export_templates import _doc, lit, split_imports


class _TypeScriptNodesMixin:
    def ts_slots(self, d: dict, attrs: tuple, holes: int = 0) -> str:
        """Positional slot arguments. A provider hole stays `undefined` so the slot is not read as the provider."""
        values = [self.llm_slot(str(d.get(attr) or "")) for attr in attrs]
        if not any(values): return ""
        parts = ["undefined"] * holes + [lit(value) if value else "undefined" for value in values]
        return ", " + ", ".join(parts)

    def mcp_call(self, data: dict, call: str, tool_expr: str, args_expr: str) -> str:
        managed = data.get("_managed_export")
        if call != "managedOperation":
            return f"callMcpTool({lit(self.mcp_prefix(data))}, {tool_expr}, {args_expr})"
        if not isinstance(managed, str):
            return f"managedOperation({tool_expr}, {args_expr})"
        return f"managedOperation({tool_expr}, {args_expr}, {lit(self.managed_prefix(data))}, {lit(managed)})"

    def approval_answer(self, name: str, d: dict, question_expr: str, prompt_expr: str, pad: str, wrap: bool = False) -> None:
        approval = d.get("approval") if isinstance(d.get("approval"), dict) else {}
        kind = str(approval.get("channel") or "").strip().lower()
        policy = d.get("_approval_policy") if isinstance(d.get("_approval_policy"), dict) else None
        deadline = d.get("_deadline") if isinstance(d.get("_deadline"), dict) else None
        judge = self.llm_slot(str(d.get("_judge_credential") or ""))
        self.add(f"{pad}const request = {{ node: {lit(name)}, question: {question_expr}, prompt: {prompt_expr} }} as Ask;")
        if wrap:
            self.add(f"{pad}request.tool = call.name;")
            self.add(f"{pad}request.args = call.args && typeof call.args === \"object\" ? call.args as Record<string, unknown> : {{}};")
        else:
            self.add(f"{pad}request.state = state as Record<string, unknown>;")
        if kind: self.add(f"{pad}request.channel = {lit(kind)};")
        if deadline: self.add(f"{pad}request.deadline = {lit(deadline)};")
        if policy: self.add(f"{pad}request.policy = {lit(policy)};")
        if judge: self.add(f"{pad}request.judge_slot = {lit(judge)};")
        if policy:
            self.add(f"{pad}const reviewed = await reviewApproval(request);")
            answered = "reviewed !== null && reviewed !== undefined ? reviewed : String(interrupt(request))" if wrap else "reviewed !== null && reviewed !== undefined ? reviewed : interrupt(request)"
            self.add(f"{pad}{'const ' if not wrap else ''}answer = {answered};")
        else:
            self.add(f"{pad}{'const ' if not wrap else ''}answer = {'String(interrupt(request))' if wrap else 'interrupt(request)'};")

    def node(self, g: Graph, nid: str, cls: str) -> None:
        n = g.nodes[nid]; t, d = n["type"], n.get("data") or {}
        name, label = g.names[nid], _doc(d.get("label") or nid)
        const = name.upper()
        head = f'{TITLES.get(t, camel(t))} node "{label}" (id: {_doc(nid)})'
        out = d.get("output_field")
        ret = (lambda expr: f"  return asUpdate({{ {lit(out)}: {expr} }});") if out else (lambda expr: f"  {expr};\n  return {{}};")
        sig = f"async function {name}(state: {cls}): Promise<Update> {{"
        self.add("")
        if t == "llm":
            self.add(f"const {const}_PROMPT = {lit(d.get('prompt') or '')};")
            self.add("")
            self.add(f"/** {head}. */")
            self.add(sig)
            self.add(f"  const prompt = render({const}_PROMPT, state);")
            files = attachments.field_of(d)
            sf = d.get("storage_file") if isinstance(d.get("storage_file"), dict) else None
            fb = d.get("fallback") if isinstance(d.get("fallback"), dict) else None  # only the model name: never its credential
            model = lit(d.get("model") or "gpt-4o-mini")
            if sf is not None:
                sf_src = sf.get("source") or "file"
                sf_ref = self.storage_file_var(sf) if sf_src == "file" else str(sf.get("field") or "")
                self.add(f"  const storageDoc = await storageReadAttachment({lit(self.storage_prefix(sf))}, {lit(sf_src)}, state, {lit(sf_ref)});")
                if files:
                    self.add(f"  const attached = [...fileList((state as Record<string, unknown>)[{lit(files)}]), ...(storageDoc ? [storageDoc] : [])];")
                else:
                    self.add("  const attached = storageDoc ? [storageDoc] : [];")
                if fb:
                    expr = f"await callLlmFilesFallback(prompt, {model}, {lit(str(fb.get('model') or '').strip())}, attached{self.ts_slots(d, ('_llm_credential', '_fallback_credential'))})"
                else:
                    expr = f"await callLlmFiles(prompt, {model}, attached{self.ts_slots(d, ('_llm_credential',), holes=1)})"
            elif fb and files:
                expr = f"await callLlmFilesFallback(prompt, {model}, {lit(str(fb.get('model') or '').strip())}, (state as Record<string, unknown>)[{lit(files)}]{self.ts_slots(d, ('_llm_credential', '_fallback_credential'))})"
            elif files:
                expr = f"await callLlmFiles(prompt, {model}, (state as Record<string, unknown>)[{lit(files)}]{self.ts_slots(d, ('_llm_credential',), holes=1)})"
            elif fb:
                expr = f"await callLlmFallback(prompt, {model}, {lit(str(fb.get('model') or '').strip())}{self.ts_slots(d, ('_llm_credential', '_fallback_credential'))})"
            else:
                expr = f"await callLlm(prompt, {model}{self.ts_slots(d, ('_llm_credential',), holes=1)})"
            self.add(ret(expr))
            self.add("}")
        elif t == "human":
            self.add(f"const {const}_PROMPT = {lit(d.get('prompt') or '')};")
            self.add("")
            self.add(f"/** {head}.")
            self.add(" *")
            self.add(" * interrupt() pauses the run and hands the question to the caller (see main()). The caller resumes it")
            self.add(" * with new Command({ resume: answer }): the node then runs again from the top and interrupt() returns it.")
            extra = []
            if (d.get("approval") or {}).get("channel"): extra.append(f"also asks on {_doc(str(d['approval']['channel']).title())}")
            if d.get("deadline"): extra.append("has a deadline with reminders")
            if approval_policy.mode(d) != "off": extra.append("has AI review of the request")
            if extra: self.add(f" * In Superstep this node {' and '.join(extra)}; that is not part of LangGraph.")
            self.add(" */")
            self.add(sig)
            if self.approval_extra(d):
                self.approval_answer(name, d, f"render({const}_PROMPT, state)", f"render({const}_PROMPT, state)", "  ")
            else:
                self.add(f"  const answer = interrupt({{ node: {lit(name)}, question: render({const}_PROMPT, state) }});")
            self.add(ret("answer"))
            self.add("}")
        elif t == "condition":
            self.add(f"/** {head}: changes nothing. The routing is route_{name}(), on the edges after it. */")
            self.add(sig)
            self.add("  void state;")
            self.add("  return {};")
            self.add("}")
            self.router(g, nid, cls)
        elif t == "join":
            self.add(f"/** {head}: runs once, after every branch that leads here has finished (see buildGraph). */")
            self.add(sig)
            self.add("  void state;")
            self.add("  return {};")
            self.add("}")
        elif t == "foreach":
            self.foreach(g, nid, cls, head)
        elif t == "decision":
            self.decision(g, nid, cls, head, sig)
        elif t == "tool":
            self.tool(g, nid, cls, head, ret, sig)
        elif t == "dataset":
            operation = d.get("operation")
            write = operation in {"insert_row", "upsert_row", "delete_row"}
            config = ", config: unknown" if write else ""
            key = ", await datasetOperationId(config)" if write else ""
            self.add(f"const {const}_ARGUMENTS = {lit(d.get('arguments') or {})};")
            self.add("")
            self.add(f"/** {head}: run a typed operation against the configured dataset. */")
            self.add(f"async function {name}(state: {cls}{config}): Promise<Update> {{")
            self.add(ret(f"await datasetCall({lit(d.get('dataset_id'))}, {lit(operation)}, {lit(d.get('fields') or [])}, renderArgs({const}_ARGUMENTS, state) as Record<string, unknown>{key})"))
            self.add("}")
        elif t == "storage":
            op = d.get("operation") or "read_file"
            prefix = self.storage_prefix(d)
            if op == "read_file":
                src = d.get("source") or "file"
                self.add(f"/** {head}: read UTF-8 text from a Private Storage file. */")
                self.add(sig)
                if src == "file":
                    fvar = self.storage_file_var(d)
                    self.add("  void state;")
                    self.add(ret(f'await storageCall({lit(prefix)}, "read_file", {{}}, {lit(fvar)})'))
                else:
                    fld = str(d.get("field") or "")
                    self.add(ret(f'await storageCall({lit(prefix)}, "read_file", {{ file_id: (state as Record<string, unknown>)[{lit(fld)}] }})'))
                self.add("}")
            elif op == "write_file":
                raw_content = d.get("content")
                is_struct = isinstance(raw_content, (dict, list))
                self.add(f"const {const}_FILENAME = {lit(str(d.get('filename') or ''))};")
                self.add(f"const {const}_CONTENT = {lit(raw_content if is_struct else str(raw_content or ''))};")
                self.add("")
                self.add(f"/** {head}: write a UTF-8 file to Private Storage. */")
                self.add(sig)
                content_expr = f"renderArgs({const}_CONTENT, state)" if is_struct else f"render({const}_CONTENT, state)"
                self.add(ret(f'await storageCall({lit(prefix)}, "write_file", {{ filename: render({const}_FILENAME, state), content: {content_expr} }}, "", {lit(name)})'))
                self.add("}")
            else:
                limit = number(d.get("limit"), int) or 20
                self.add(f"const {const}_QUERY = {lit(str(d.get('query') or ''))};")
                self.add("")
                self.add(f"/** {head}: list files in a Private Storage collection. */")
                self.add(sig)
                self.add(ret(f'await storageCall({lit(prefix)}, "list_files", {{ query: render({const}_QUERY, state), limit: {limit} }})'))
                self.add("}")
        elif t == "retriever":
            self.add(f"const {const}_QUERY = {lit(d.get('query') or '')};")
            self.add("")
            self.add(f"/** {head}: the chunks of a knowledge base that best match the query (see retrieve). */")
            self.add(sig)
            self.add(ret(f"await retrieve({lit(self.kb_prefix(d))}, render({const}_QUERY, state), {number(d.get('top_k'), int) or 4})"))
            self.add("}")
        elif t == "mcp":
            info = d.get("_browser_export")
            if isinstance(info, dict):
                self.add(f"const {const}_ARGUMENTS = {lit(d.get('arguments') or {})};")
                self.add("")
                self.add(f"/** {head}: browser tool {lit(_doc(d.get('tool')))}. */")
                self.add(sig)
                self.add(ret(self.browser_expr(info, d, f"renderArgs({const}_ARGUMENTS, state)")))
                self.add("}")
            else:
                call = "managedOperation" if d.get("_managed_export") else "callMcpTool"
                self.add(f"const {const}_ARGUMENTS = {lit(d.get('arguments') or {})};")
                self.add("")
                self.add(f"/** {head}: MCP tool {lit(_doc(d.get('tool')))} (see {call}). */")
                self.add(sig)
                if d.get("_managed_export") is True: self.add("  // TODO: implement this managed step; the placeholder throws until replaced.")
                self.add(ret(f"await {self.mcp_call(d, call, lit(d.get('tool') or ''), f'renderArgs({const}_ARGUMENTS, state)')}"))
                self.add("}")
        elif t == "email":
            self.email(g, nid, cls, head, sig)
        elif t == "agent":
            self.agent(g, nid, cls, head, sig)
        elif t == "subgraph":
            ref = g.refs.get(nid) or ""
            build = self.built[ref][1] if ref in self.built else None
            self.add(f"// {head}: the workflow \"{_doc(self.built[ref][0].title) if build else _doc(ref)}\" runs as a subgraph.")
            self.add(f"// buildGraph() adds {build or 'it'}() as the node: a compiled graph can be a node of another graph.")
            if build is None:
                self.add(f"/** {head}: TODO: the workflow {_doc(ref)} was not found when this file was exported. */")
                self.add(sig)
                self.add("  void state;")
                self.add(f"  throw new Error({lit(f'{head}: the subgraph workflow {ref} was not found when this file was exported (deleted, or not shared with you)')});")
                self.add("}")
        else:  # subgraph_exit or an unknown type: a pass-through
            self.add(f"/** {head}. */")
            self.add(sig)
            self.add("  void state;")
            self.add("  return {};")
            self.add("}")
        if (names := self.inputs(g, nid)):
            fields = {f["name"]: f for f in self.all_fields(g)}
            self.add("")
            self.add(f"// {camel(name)}Input: the only fields {name}() sees (input in buildGraph).")
            self.add(f"const {camel(name)}Input = Annotation.Root({{ {', '.join(f'{lit(x)}: {self.ann(fields[x])}' for x in names)} }});")

    def router(self, g: Graph, nid: str, cls: str) -> None:
        d = g.nodes[nid].get("data") or {}; fld = (d.get("field") or "").strip()
        labels = [e.get("label") for e in g.out(nid)]
        default = d.get("default") or ("default" if "default" in labels else None)
        self.add("")
        self.add(f"/** The branch to take after \"{_doc(d.get('label') or nid)}\": the edge label that state[{_doc(lit(fld))}] names. */")
        self.add(f"function route_{g.names[nid]}(state: {cls}): string {{")
        self.add(f"  const raw: unknown = statePath(state as Record<string, unknown>, {lit(fld)});" if "." in fld
                 else f"  const raw: unknown = (state as Record<string, unknown>)[{lit(fld)}];")
        self.add("  const value = (raw === null || raw === undefined ? \"\" : String(raw)).trim();")
        self.add(f"  const label = pickBranch(value, {lit(labels)});")
        if default and default in labels:
            self.add(f"  return label ?? {lit(default)};")
        else:
            msg = lit(f"{one_line(d.get('label') or nid)}: no edge label matches (and no default) ")
            self.add(f"  if (label === null) throw new Error({msg} + JSON.stringify(value.slice(0, 100)));")
            self.add("  return label;")
        self.add("}")

    def foreach(self, g: Graph, nid: str, cls: str, head: str) -> None:
        d = g.nodes[nid].get("data") or {}; name, cur = g.names[nid], g.cursors[nid]
        src, item, idx = d.get("items_field") or "", d.get("item_field") or "", d.get("index_field")
        cap = foreach.max_items(d)
        self.add(f"/** {head}: one item of state[{_doc(lit(src))}] per visit, in order.")
        self.add(" *")
        self.add(" * The \"each\" edge leads into the loop body, which comes back here; after the last item the \"done\" edge")
        self.add(f" * leaves the loop. The position is kept in state[{_doc(lit(cur))}]. */")
        self.add(f"async function {name}(state: {cls}): Promise<Update> {{")
        self.add(f"  const items: unknown = (state as Record<string, unknown>)[{lit(src)}] ?? [];")
        self.add(f"  if (!Array.isArray(items) || items.length > {cap}) {{")
        self.add(f"    throw new Error({lit(f'{one_line(d.get('label') or nid)}: state[{lit(src)}] must be a list of at most {cap} items')});")
        self.add("  }")
        self.add(f"  const position = (state as Record<string, unknown>)[{lit(cur)}] as number | undefined ?? 0;")
        self.add(f"  if (position >= items.length) return asUpdate({{ {lit(cur)}: 0 }});  // finished: back to 0 for an enclosing loop")
        upd = f"{lit(cur)}: position + 1, {lit(item)}: items[position]" + (f", {lit(idx)}: position" if idx else "")
        self.add(f"  return asUpdate({{ {upd} }});")
        self.add("}")
        self.add("")
        self.add(f"function route_{name}(state: {cls}): string {{")
        self.add(f"  return (state as Record<string, unknown>)[{lit(cur)}] ? \"each\" : \"done\";")
        self.add("}")

    def decision(self, g: Graph, nid: str, cls: str, head: str, sig: str) -> None:
        d = g.nodes[nid].get("data") or {}; const = g.names[nid].upper()
        self.add(f"const {const}_TEXT = {lit(d.get('text') or '')};")
        self.add(f"const {const}_QUESTIONS: Question[] = {lit(self.questions(d))};")
        self.add("")
        self.add(f"/** {head}: answers each question about the text (see decide). */")
        self.add(sig)
        self.add(f"  const text = String(renderArgs({const}_TEXT, state));")
        self.add("  const update: Record<string, unknown> = {};")
        self.add("  const answers: Record<string, unknown> = {};")
        self.add(f"  for (const question of {const}_QUESTIONS) {{")
        self.add(f"    const answer = await decide(text, {{ ...question, instructions: render(question.instructions, state) }}{self.ts_slots(d, ('_llm_credential',))});")
        self.add("    answers[question.id] = { type: question.type, [question.type]: answer };")
        self.add("    if (question.field) update[question.field] = answer;")
        self.add("  }")
        if d.get("output_field"): self.add(f"  update[{lit(d['output_field'])}] = answers;")
        self.add("  return asUpdate(update);")
        self.add("}")

    def tool(self, g: Graph, nid: str, cls: str, head: str, ret, sig: str) -> None:
        d = g.nodes[nid].get("data") or {}; name, const = g.names[nid], g.names[nid].upper()
        mode = d.get("mode") or "function"
        lang = str(d.get("language") or "python")
        if mode == "http":
            method = str(d.get("method") or "GET")
            self.add(f"const {const}_URL = {lit(d.get('url') or '')};")
            self.add(f"const {const}_BODY = {lit(d.get('body') or '')};")
            self.add("")
            self.add(f"/** {head}: an HTTP request; the JSON reply (or the text) is the result.")
            self.add(" * The studio only calls public addresses and never follows redirects. */")
            self.add(sig)
            body = "undefined" if method in ("GET", "HEAD") else f"render({const}_BODY, state)"
            self.add(f"  const result = await httpRequest({lit(nid)}, {lit(method)}, render({const}_URL, state), {body});")
            self.add(ret("result"))
            self.add("}")
        elif mode == "code" and lang == "typescript":
            imports, rest = split_imports(d.get("code") or "export function main(state: State) {\n  return null\n}\n")
            for imp in imports:
                if imp not in self.imports: self.imports.append(imp)
            code = f"{camel(name)}Code"
            self.add(f"// {head}: the node's TypeScript as written on the canvas (its imports are at the top of the")
            self.add("// file). In the studio it runs in a sandbox without network access; here it runs in this process.")
            self.add(f"const {code} = (() => {{")
            for ln in rest: self.add(f"  {ln}" if ln.strip() else "")
            self.add("  return main;")
            self.add("})();")
            self.add("")
            self.add(f"/** {head}: main(state) gives the result. */")
            self.add(sig)
            self.add(ret(f"await {code}(structuredClone(state))"))
            self.add("}")
        elif mode == "code":
            msg = f"{head} is {lang} code: not implemented in TS export (port it to TypeScript)"
            self.add(f"/** {head}: written in {_doc(lang)} on the canvas, which this TypeScript file cannot run.")
            self.add(" * TODO: port the node's code to TypeScript. */")
            self.add(sig)
            self.add("  void state;")
            self.add(f"  throw new Error({lit(msg)});")
            self.add("}")
        else:
            fn = d.get("function") or ""
            msg = f"{head} calls the Python function {fn}: not implemented in TS export (port it to TypeScript)"
            self.add(f"/** {head}: the server's Python function {_doc(fn)}(state), which this file cannot call.")
            self.add(" * TODO: port the function to TypeScript (the Python export has its source). */")
            self.add(sig)
            self.add("  void state;")
            self.add(f"  throw new Error({lit(msg)});")
            self.add("}")

    def email(self, g: Graph, nid: str, cls: str, head: str, sig: str) -> None:
        d = g.nodes[nid].get("data") or {}; const = g.names[nid].upper()
        self.add(f"const {const}_SUBJECT = {lit(d.get('subject') or '')};")
        self.add(f"const {const}_BODY = {lit(d.get('body') or '')};")
        self.add("")
        self.add(f"/** {head}: builds the message from the state (see sendEmail). */")
        self.add(sig)
        self.add("  const message: Message = {")
        for k in ("to", "cc", "bcc"):
            self.add(f"    {k}: addresses(renderArgs({lit(d[k])}, state))," if d.get(k) else f"    {k}: [],")
        self.add(f"    subject: render({const}_SUBJECT, state).split(/\\s+/).filter(Boolean).join(\" \"),")
        self.add(f"    body: render({const}_BODY, state),")
        self.add(f"    node: {lit(g.names[nid])},")
        self.add(f"    sends: {'true' if d.get('_email_sends') else 'false'},  // an SMTP credential in the studio (not exported): a real send")
        self.add("  };")
        out = d.get("output_field")
        if out: self.add(f"  return asUpdate({{ {lit(out)}: await sendEmail(message) }});")
        else:
            self.add("  await sendEmail(message);")
            self.add("  return {};")
        self.add("}")

