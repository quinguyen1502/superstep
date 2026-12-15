"""TypeScript export templates and code generation for Agent nodes and hand-offs."""
from __future__ import annotations
from . import agents, approval_policy, attachments, dataset_nodes
from .browser_export import export_binding
from .export_common import Graph, number, one_line
from .templating import refs
from .typescript_export_templates import LANGCHAIN, _doc, lit

AGENT_FILES = r'''

/** callAgent() for a conversation whose user message carries `files`. */
async function callAgentFiles(messages: ChatMessage[], tools: ToolSpec[] | null, model: string, slot?: string): Promise<[string, ToolCall[]]> {
  const files = messages.filter((m) => m.role === "user").flatMap((m) => fileList(m.files));
  if (!resolveModel(undefined, slot)[0]) {
    const [text, calls] = mockAgent(messages, tools, model);
    return [text && files.length ? `${text}\n${filesNote(files)}` : text, calls];
  }
  return callAgent(messages.map((m) => {
    if (!m.files) return m;
    const [content, images] = withFiles(m.content, m.files);
    return { role: "user", content, images };
  }), tools, model, slot);
}
'''

HANDOFF = r'''
// --- Hand-offs -----------------------------------------------------------------------------------------------
// An Agent node with hand-off targets offers the model one transfer_to_<agent> tool per target. Calling one ends the
// agent: its hand-off node records who takes over, and a conditional edge goes to that agent, which continues the
// conversation. MAX_HANDOFFS bounds a run; past it the tools are gone and the agent answers itself.
const HANDOFF_NOTE = "The conversation was handed off to you by {source}.{reason} Continue it and answer the person yourself.";
const NOT_RUN = "Not run: the conversation was handed off";
const NO_MORE = "You cannot hand the conversation off again in this run: answer the person yourself.";
/** A hand-off on its way to the next agent. */
type Handoff = { from: string; to: string; reason: string; messages: ChatMessage[] };

/** What the next agent sees: the person's messages and the agents' replies, without tool calls and results. */
function carried(messages: ChatMessage[]): ChatMessage[] {
  return messages.filter(m => m.role === "user" || (m.role === "assistant" && !m.tool_calls?.length && m.content))
    .map(m => ({ role: m.role, content: m.content }));
}
'''

AGENT = r'''
// --- Agents --------------------------------------------------------------------------------------------------
// An Agent node is a loop of two nodes: the model node asks the model, which answers or asks for tool calls, and the
// tool node runs that round's calls. They run together unless the node turns that off. Without LLM_PROVIDER,
// callAgent() is an offline mock: it calls the tools the task names, then answers with the last result.
const MAX_CALLS_PER_ROUND = 8;
const RESULT_CHARS = 8000;  // a tool result goes back to the model shortened to this
const STEP_CHARS = 2000;  // ... and into the steps field shortened to this

/** Calls of one round that run together. Off is one. Otherwise 4, or STUDIO_AGENT_PARALLEL_TOOLS when it is 1..8.
 * env() is the reader above: Node has no Deno, and Deno without --allow-env must stay at the default. */
function waveCap(enabled: boolean): number {
  if (!enabled) return 1;
  const raw = env("STUDIO_AGENT_PARALLEL_TOOLS");
  if (raw == null || !raw.trim()) return 4;
  const n = Number(raw);
  return Number.isInteger(n) && n >= 1 && n <= 8 ? n : 4;
}

type Schema = { type?: string; properties?: Record<string, unknown>; required?: string[]; additionalProperties?: boolean };
type ToolSpec = { name: string; description: string; parameters: Schema };
type ToolCall = { id: string; name: string; args: unknown };
type ChatMessage = { role: string; content: string; tool_calls?: ToolCall[]; tool_call_id?: string; name?: string; files?: unknown; images?: unknown[] };
type AgentStep = { tool: string; args: unknown; result: string; status: string; ms: number; approval?: string };
/** An Agent node's conversation, in its own state field while the loop runs. */
type AgentChat = { messages: ChatMessage[]; pending: ToolCall[]; rounds: number; steps: AgentStep[]; answer: string | null
  handoff?: { to: string; reason: string } | null; no_more?: boolean };

const WORDS = /[\p{L}\p{N}_]+/gu;

/** The last user message and the tool results after it. */
function agentTask(messages: ChatMessage[]): [string, ChatMessage[]] {
  const last = messages.map((m) => m.role).lastIndexOf("user");
  return [last >= 0 ? messages[last].content || "" : "", messages.slice(last + 1).filter((m) => m.role === "tool")];
}

/** Offline agent: with no tool result yet it calls every tool the task names (or the best match), then answers. */
function mockAgent(messages: ChatMessage[], tools: ToolSpec[] | null, model: string): [string, ToolCall[]] {
  const [task, results] = agentTask(messages);
  if (tools?.length && !results.length) {
    const words = new Set(task.toLowerCase().match(WORDS));
    const score = (t: ToolSpec) =>
      [...new Set(`${t.name.replaceAll("_", " ")} ${t.description || ""}`.toLowerCase().match(WORDS))].filter((w) => words.has(w)).length;
    const named = tools.filter((t) => new RegExp("(^|[^a-z0-9_])" + t.name.toLowerCase() + "([^a-z0-9_]|$)").test(task.toLowerCase()));
    const picked = named.length >= 2 ? named : [tools.reduce((a, t) => (score(t) > score(a) ? t : a))];
    const calls: ToolCall[] = picked.map((best, i) => {
      const required = best.parameters?.required ?? [];
      const empty: Record<string, unknown> = { number: 0, integer: 0, boolean: false, array: [], object: {} };
      type Schema = { type?: unknown; enum?: unknown[]; properties?: Record<string, Schema> };
      const text = (v: Schema) => (v.type ?? "string") === "string" || (Array.isArray(v.type) && v.type.includes("string"));
      // the task text, the first enum value, or an object of text properties
      const value = (v: Schema): unknown => {
        if (v.enum?.length) return v.enum[0];
        if (text(v)) return task;
        if (v.type === "object" && v.properties) {
          return Object.fromEntries(Object.entries(v.properties).filter(([, p]) => text(p ?? {})).map(([k, p]) => [k, value(p ?? {})]));
        }
        return empty[String(v.type)] ?? null;
      };
      const props = (best.parameters?.properties ?? {}) as Record<string, Schema>;
      const args: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(props)) {
        const schema = v !== null && typeof v === "object" ? v : {};
        if (required.includes(k) || (schema.type ?? "string") === "string") args[k] = value(schema);
      }
      if ((args.operation === "insert_row" || args.operation === "upsert_row") && props.values) {
        args.values = value(props.values);  // a Dataset write tool: the mock writes the task text
      }
      return { id: `mock_call_${i + 1}`, name: best.name, args };
    });
    return ["", calls];
  }
  const said = results.length ? results.at(-1)!.content || "" : task.trim() ? task.trim().split(/\r?\n/).at(-1)! : "";
  return [`[mock:${model}] Answer: ${[...said].slice(0, 200).join("")}`, []];
}

/** One model call: [text, tool calls]. With tools null the model has to answer. */
async function callAgent(messages: ChatMessage[], tools: ToolSpec[] | null, model: string, slot?: string): Promise<[string, ToolCall[]]> {
  const [chosen, kwargs] = resolveModel(undefined, slot);
  if (!chosen) return mockAgent(messages, tools, model);
  const { initChatModel } = await import("%(langchain)s");
  // deno-lint-ignore no-explicit-any
  const llm = await initChatModel(model, { modelProvider: chosen, ...kwargs } as any);
  // LangChain.js turns { role, content, tool_calls, tool_call_id } objects into its message classes.
  // deno-lint-ignore no-explicit-any
  const history: any[] = messages.map((m) =>
    m.tool_calls ? { ...m, tool_calls: m.tool_calls.map((c) => ({ ...c, args: c.args ?? {} })) }
    : m.images?.length ? { role: m.role, content: [{ type: "text", text: m.content }, ...m.images] } : m
  );
  const reply = tools?.length
    ? await llm.bindTools(tools.map((t) => ({ type: "function" as const, function: t }))).invoke(history)
    : await llm.invoke(history);
  const text = typeof reply.content === "string"
    ? reply.content
    : reply.content.map((b) => ("text" in b && typeof b.text === "string" ? b.text : "")).join("");
  return [text.trim(), (reply.tool_calls ?? []).map((c, i) => ({ id: c.id || `call_${i}`, name: c.name, args: c.args ?? {} }))];
}

const JSON_TYPES: Record<string, (v: unknown) => boolean> = {
  string: (v) => typeof v === "string",
  number: (v) => typeof v === "number",
  integer: (v) => Number.isInteger(v),
  boolean: (v) => typeof v === "boolean",
  array: (v) => Array.isArray(v),
  object: (v) => v !== null && typeof v === "object" && !Array.isArray(v),
};

/** Why the model's arguments do not fit the tool's parameters: required names and top-level JSON types. */
function checkArguments(schema: Schema, args: unknown): string | null {
  if (!JSON_TYPES.object(args)) return "arguments must be a JSON object";
  const given = args as Record<string, unknown>;
  const missing = (schema.required ?? []).filter((k) => !Object.hasOwn(given, k));
  if (missing.length) return `missing argument(s): ${missing.join(", ")}`;
  for (const [k, v] of Object.entries(given)) {
    const prop = Object.hasOwn(schema.properties ?? {}, k) ? schema.properties![k] : null;
    const want = prop !== null && typeof prop === "object" && "type" in prop ? prop.type : null;
    if (typeof want !== "string" || !Object.hasOwn(JSON_TYPES, want) || v === null) continue;
    if (!JSON_TYPES[want](v)) return `argument ${k} must be of type ${want}`;
  }
  return null;
}

function toolText(value: unknown): string {
  return typeof value === "string" ? value : pyJson(value);
}

function shorten(s: string, n: number): string {
  const chars = [...s];
  return chars.length <= n ? s : chars.slice(0, n).join("") + `… (shortened from ${chars.length} characters)`;
}
''' % {"langchain": LANGCHAIN}


class _TypeScriptAgentMixin:
    def agent(self, g: Graph, nid: str, cls: str, head: str, sig: str) -> None:
        """An Agent node as the studio runs it, as in the Python file: an entry node, the model node and the
        tool node in a loop, and an end node, with the conversation in its own state field."""
        d = g.nodes[nid].get("data") or {}; name, const, a = g.names[nid], g.names[nid].upper(), g.agents[nid]
        chat, model, tool, end = lit(a["chat"]), a["model"], a["tool"], a["exit"]
        approval = [t.get("name") for t in d.get("tools") or [] if isinstance(t, dict) and t.get("approval")]
        who = one_line(d.get("label") or nid)
        if d.get("system_prompt"): self.add(f"const {const}_SYSTEM = {lit(d['system_prompt'])};")
        self.add(f"const {const}_PROMPT = {lit(d.get('prompt') or '')};")
        self.add("// The tools the model may call: their names, what they do, and the JSON Schema of their arguments.")
        self.add(f"const {const}_TOOLS: ToolSpec[] = {lit(agents.specs(self.tool_spec_data(d)))};")
        self.add(f"const {const}_PARALLEL = {str(d.get('parallel_tool_calls') is not False).lower()};")
        if approval: self.add(f"const {const}_NEEDS_APPROVAL = {lit(approval)};  // these ask a person first (interrupt)")
        for t in d.get("tools") or []:
            if isinstance(t, dict) and t.get("source") == "http":
                self.add(f"const {self.http_key(const, t)}_URL = {lit(t.get('url') or '')};")
                self.add(f"const {self.http_key(const, t)}_BODY = {lit(t.get('body') or '')};")
        hs = self.handoff_tools(g, nid) if "handoff" in a else []
        if hs:
            self.add("// Hand-offs: the transfer tools the model may call, and the agent each one leads to.")
            self.add(f"const {const}_HANDOFF_TOOLS: ToolSpec[] = {lit(self.handoff_specs(hs))};")
            self.add(f"const {const}_HANDOFFS: Record<string, {{ to: string; label: string }}> = {lit({h['name']: {'to': h['node'], 'label': h['label']} for h in hs})};")
        self.add(f"const {const}_MAX_ROUNDS = {self.rounds(d)};")
        self.add("")
        self.add(f"/** {head}: starts the conversation in state[{_doc(chat)}].")
        self.add(" *")
        self.add(" * Then the model and the tools take turns, one node each:")
        self.add(f" * - {model}() asks the model, which answers or asks for tool calls;")
        self.add(f" * - {tool}() runs one tool call (route_{model}() and route_{tool}() pick the next node);")
        self.add(f" * - {end}() writes the answer. */")
        self.add(sig)
        if nid in self.receivers(g):
            self.add(f"  const got = state[{lit(self.HANDOFF_FIELD)}];")
            self.add(f"  if (got && got.to === {lit(name)}) {{  // handed off to this agent: the note, then the conversation so far")
            self.add("    const reason = got.reason ? ` Reason: ${got.reason}.` : \"\";")
            sys_ = f"render({const}_SYSTEM, state), " if d.get("system_prompt") else ""
            self.add(f"    const system = [{sys_}HANDOFF_NOTE.replace(\"{{source}}\", got.from).replace(\"{{reason}}\", reason)].filter(Boolean).join(\"\\n\\n\");")
            self.add(f"    const messages: ChatMessage[] = [{{ role: \"system\", content: system }}, ...got.messages, {{ role: \"user\", content: render({const}_PROMPT, state) }}];")
            self.add(f"    return asUpdate({{ {chat}: {{ messages, pending: [], rounds: 0, steps: [], answer: null }}, {lit(self.HANDOFF_FIELD)}: null }});")
            self.add("  }")
        self.add("  const messages: ChatMessage[] = [];")
        if d.get("system_prompt"): self.add(f"  messages.push({{ role: \"system\", content: render({const}_SYSTEM, state) }});")
        if d.get("history_field"):
            self.add(f"  const history: unknown = (state as Record<string, unknown>)[{lit(d['history_field'])}];")
            self.add("  for (const m of Array.isArray(history) ? history : []) {  // the earlier turns of a chat")
            self.add("    if (m && (m.role === \"user\" || m.role === \"assistant\") && typeof m.content === \"string\") {")
            self.add("      messages.push({ role: m.role, content: m.content });")
            self.add("    }")
            self.add("  }")
            self.add(f"  const prompt = render({const}_PROMPT, state);")
            self.add("  const tail = messages[messages.length - 1];")
            self.add("  if (tail && tail.role === \"user\" && prompt.includes(String(tail.content).trim())) messages.pop();  // the current chat message, already in the prompt")
        files = attachments.field_of(d)
        if files: self.add(f"  messages.push({{ role: \"user\", content: render({const}_PROMPT, state), files: fileList((state as Record<string, unknown>)[{lit(files)}]) }});")
        else: self.add(f"  messages.push({{ role: \"user\", content: render({const}_PROMPT, state) }});")
        self.add(f"  return asUpdate({{ {chat}: {{ messages, pending: [], rounds: 0, steps: [], answer: null }} }});")
        self.add("}")
        self.add("")
        self.add(f"/** {_doc(who)}: one model call. After {const}_MAX_ROUNDS rounds the model gets no tools, so it has to answer. */")
        self.add(f"async function {model}(state: {cls}): Promise<Update> {{")
        self.add(f"  const chat: AgentChat = {{ ...state[{chat}]! }};")
        self.add(f"  const last = chat.rounds >= {const}_MAX_ROUNDS;")
        call = "callAgentFiles" if attachments.field_of(d) else "callAgent"
        if hs:
            self.add(f"  const can = (state[{lit(self.COUNT_FIELD)}] ?? 0) < MAX_HANDOFFS;")
            self.add("  if (!can && !chat.no_more) {  // the run's hand-offs are used up: say so once")
            self.add("    chat.messages = [{ role: \"system\", content: NO_MORE }, ...chat.messages];")
            self.add("    chat.no_more = true;")
            self.add("  }")
            self.add(f"  const tools = can ? [...{const}_TOOLS, ...{const}_HANDOFF_TOOLS] : {const}_TOOLS;")
            self.add(f"  const [text, asked] = await {call}(chat.messages, last ? null : tools, {lit(d.get('model') or 'gpt-4o-mini')}{self.ts_slots(d, ('_llm_credential',))});")
        else:
            self.add(f"  const [text, asked] = await {call}(chat.messages, last ? null : {const}_TOOLS, {lit(d.get('model') or 'gpt-4o-mini')}{self.ts_slots(d, ('_llm_credential',))});")
        self.add("  const calls: ToolCall[] = last ? [] : asked.map((c, i) => ({ id: String(c.id || `call_${i}`), name: String(c.name || \"\"), args: c.args }));")
        self.add("  if (!last) chat.rounds += 1;")
        self.add("  chat.messages = [...chat.messages, { role: \"assistant\", content: text, ...(calls.length ? { tool_calls: calls } : {}) }];")
        if hs:
            self.add(f"  const first = can ? calls.find(c => c.name in {const}_HANDOFFS) : undefined;")
            self.add("  if (first) {  // the hand-off wins: the other calls of the round are answered, not run")
            self.add(f"    const h = {const}_HANDOFFS[first.name];")
            self.add("    for (const c of calls) {")
            self.add("      chat.messages = [...chat.messages, { role: \"tool\", tool_call_id: c.id, name: c.name, content: c === first ? `Handed off to ${h.label}` : NOT_RUN }];")
            self.add("      if (c !== first) chat.steps = [...chat.steps, { tool: c.name, args: c.args, result: NOT_RUN, status: \"not_run\", ms: 0 }];")
            self.add("    }")
            self.add("    const args = (first.args && typeof first.args === \"object\" ? first.args : {}) as Record<string, unknown>;")
            self.add("    chat.pending = [];")
            self.add("    chat.handoff = { to: h.to, reason: String(args.reason ?? \"\").slice(0, 500) };")
            self.add(f"    return asUpdate({{ {chat}: chat }});")
            self.add("  }")
        self.add("  chat.pending = calls.slice(0, MAX_CALLS_PER_ROUND);")
        self.add("  for (const c of calls.slice(MAX_CALLS_PER_ROUND)) {  // every call needs an answer, but these never run")
        self.add("    const why = `Refused: at most ${MAX_CALLS_PER_ROUND} tool calls per round`;")
        self.add("    chat.messages = [...chat.messages, { role: \"tool\", tool_call_id: c.id, name: c.name, content: why }];")
        self.add("    chat.steps = [...chat.steps, { tool: c.name, args: c.args, result: why, status: \"refused\", ms: 0 }];")
        self.add("  }")
        self.add("  if (!calls.length) chat.answer = text;")
        self.add(f"  return asUpdate({{ {chat}: chat }});")
        self.add("}")
        self.add("")
        if hs:
            self.add("/** After a model call: \"handoff\" when it handed off, \"tool\" while tool calls wait, else \"done\". */")
            self.add(f"function route_{model}(state: {cls}): string {{")
            self.add(f"  if (state[{chat}]?.handoff) return \"handoff\";")
        else:
            self.add("/** After a model call: \"tool\" while tool calls wait, else \"done\". */")
            self.add(f"function route_{model}(state: {cls}): string {{")
        self.add(f"  return state[{chat}]?.pending.length ? \"tool\" : \"done\";")
        self.add("}")
        if hs:
            hn = a["handoff"]
            self.add("")
            self.add(f"/** {_doc(who)} hands off: the conversation so far goes to the next agent, and this one ends without answering. */")
            self.add(f"function {hn}(state: {cls}): Update {{")
            self.add(f"  const chat = state[{chat}]!;")
            self.add(f"  const handoff: Handoff = {{ from: {lit(who)}, to: chat.handoff!.to, reason: chat.handoff!.reason, messages: carried(chat.messages) }};")
            self.add(f"  return asUpdate({{ {chat}: null, {lit(self.HANDOFF_FIELD)}: handoff, {lit(self.COUNT_FIELD)}: (state[{lit(self.COUNT_FIELD)}] ?? 0) + 1 }});")
            self.add("}")
            self.add("")
            self.add("/** The agent the hand-off goes to. */")
            self.add(f"function route_{hn}(state: {cls}): string {{")
            self.add(f"  return state[{lit(self.HANDOFF_FIELD)}]!.to;")
            self.add("}")
        self.agent_calls(d, name, const, cls)
        self.add("")
        self.add(f"/** {_doc(who)}: runs the tool calls waiting from the model and gives the results back, in the model's order.")
        self.add(f" * With {const}_PARALLEL on, up to waveCap() calls run together. A failure becomes that call's result;")
        self.add(" * the others still finish.")
        if approval:
            self.add(f" * A tool in {const}_NEEDS_APPROVAL runs on its own and asks first with interrupt(): \"approved\" runs the call;")
            self.add(" * any other answer rejects it, and the model is told why. On resume the node runs again from the top.")
        if (d.get("approval") or {}).get("channel") or d.get("deadline"):
            self.add(" * In Superstep the approval can also go to a channel and have a deadline; that is not part of LangGraph.")
        if approval_policy.mode(d) != "off":
            self.add(" * In Superstep a model can review the request first (AI review); suggest mode still asks, and auto mode may answer.")
        self.add(" */")
        self.add(f"async function {tool}(state: {cls}{', config: unknown' if self.dataset_writes(d) else ''}): Promise<Update> {{")
        self.add(f"  const chat: AgentChat = {{ ...state[{chat}]! }};")
        self.add("  const pending = [...chat.pending];")
        self.add(f"  let n = Math.min(waveCap({const}_PARALLEL), pending.length);")
        if approval:
            self.add("  for (let i = 0; i < n; i++) {")
            self.add(f"    if ({const}_NEEDS_APPROVAL.includes(pending[i].name)) {{ n = i === 0 ? 1 : i; break; }}")
            self.add("  }")
        self.add("  const batch = pending.slice(0, n);")
        self.add("  chat.pending = pending.slice(n);")
        dataset_tools = [tool["name"] for tool in d.get("tools") or [] if isinstance(tool, dict) and tool.get("source") == "dataset"]
        storage_tools = [tool["name"] for tool in d.get("tools") or [] if isinstance(tool, dict) and tool.get("source") == "storage"]
        writes = self.dataset_writes(d)
        if writes:
            self.add("  const stepId = await datasetOperationId(config);  // one receipt per model call: this step plus the call id")
        self.add("  async function one(call: ToolCall): Promise<[ChatMessage, AgentStep]> {")
        if dataset_tools:
            self.add(f"    const dataset = {lit(dataset_tools)}.includes(call.name);")
            self.add("    let count: number | null = null;")
        self.add(f"    const spec = {const}_TOOLS.find((t) => t.name === call.name);")
        self.add("    const problem = spec ? checkArguments(spec.parameters, call.args) : null;")
        if approval:
            self.add("    let answer: string | null = null;")
            self.add(f"    if (spec && problem === null && {const}_NEEDS_APPROVAL.includes(call.name)) {{")
            self.add(f"      const question = {lit(who + ' wants to call ')} + call.name + \" with these arguments:\\n\"")
            self.add("        + JSON.stringify(call.args, null, 2)")
            self.add("        + \"\\nApprove to run it, or reject it. A text reply rejects it and tells the model why.\";")
            if self.approval_extra(d):
                self.approval_answer(name, d, "question", "question", "      ", wrap=True)
            else:
                self.add(f"      answer = String(interrupt({{ node: {lit(name)}, question }}));")
            self.add("    }")
        self.add("    const started = performance.now();")
        self.add("    let status: string, result: string;")
        self.add("    if (!spec) {")
        self.add(f"      [status, result] = [\"error\", `Unknown tool ${{call.name}}: use one of ${{{const}_TOOLS.map((t) => t.name).sort().join(\", \")}}`];")
        self.add("    } else if (problem) {")
        self.add("      [status, result] = [\"error\", `Invalid arguments for ${call.name}: ${problem}`];")
        if approval:
            self.add("    } else if (answer !== null && answer.trim().toLowerCase() !== \"approved\") {")
            self.add("      const comment = answer.trim().toLowerCase() === \"rejected\" ? \"\" : answer.trim();")
            self.add("      [status, result] = [\"rejected\", \"Rejected by a reviewer\" + (comment ? `: ${comment}` : \"\")];")
        self.add("    } else {")
        self.add("      try {")
        if dataset_tools:
            if writes:
                self.add("        const operationId = await datasetOperationId({ metadata: { langgraph_checkpoint_ns: stepId + \"#\" + call.id } });")
                self.add(f"        const value = await call_{name}_tool(call.name, call.args as Record<string, unknown>, state, operationId);")
            else:
                self.add(f"        const value = await call_{name}_tool(call.name, call.args as Record<string, unknown>, state);")
            self.add("        if (dataset) count = Array.isArray((value as { rows?: unknown[] }).rows) ? (value as { rows: unknown[] }).rows.length : 1;")
            self.add("        [status, result] = [\"ok\", toolText(value)];")
        else:
            self.add(f"        [status, result] = [\"ok\", toolText(await call_{name}_tool(call.name, call.args as Record<string, unknown>, state))];")
        self.add("      } catch (error) {  // the model hears about the failure and can try something else")
        self.add("        const paused = error instanceof Error ? error.name : \"\";")
        self.add("        if (paused === \"GraphInterrupt\" || paused === \"GraphBubbleUp\") throw error;")
        self.add("        [status, result] = [\"error\", `The tool failed: ${error instanceof Error ? error.message : error}`];")
        self.add("      }")
        self.add("    }")
        self.add("    const step: AgentStep = { tool: call.name, args: call.args, result: shorten(result, STEP_CHARS), status,")
        self.add("      ms: Math.round((performance.now() - started) * 100) / 100 };")
        if storage_tools:
            self.add(f"    if ({lit(storage_tools)}.includes(call.name) && step.args && typeof step.args === \"object\" && !Array.isArray(step.args)) {{")
            self.add("      step.args = Object.fromEntries(Object.entries(step.args as Record<string, unknown>).filter(([k]) => k !== \"content\"));")
            self.add("    }")
        if dataset_tools:
            if writes:
                self.add("    const operation = (call.args as Record<string, unknown> | null)?.operation;")
                self.add("    if (dataset) Object.assign(step, { args: {}, result: \"\", dataset: { count, ...(operation === \"insert_row\" || operation === \"upsert_row\" ? { operation } : {}) } });")
            else:
                self.add("    if (dataset) Object.assign(step, { args: {}, result: \"\", dataset: { count } });")
        if approval: self.add("    if (answer !== null) step.approval = status === \"rejected\" ? \"rejected\" : \"approved\";")
        self.add("    const message: ChatMessage = { role: \"tool\", tool_call_id: call.id, name: call.name, content: shorten(result, RESULT_CHARS) };")
        self.add("    return [message, step];")
        self.add("  }")
        self.add("  const pairs = n <= 1 ? [await one(batch[0])] : await Promise.all(batch.map((call) => one(call)));")
        self.add("  for (const [message, step] of pairs) {")
        self.add("    chat.messages = [...chat.messages, message];")
        self.add("    chat.steps = [...chat.steps, step];")
        self.add("  }")
        self.add(f"  return asUpdate({{ {chat}: chat }});")
        self.add("}")
        self.add("")
        self.add("/** After a batch of tool calls: another batch if any remain, else back to the model. */")
        self.add(f"function route_{tool}(state: {cls}): string {{")
        self.add(f"  return state[{chat}]?.pending.length ? \"tool\" : \"model\";")
        self.add("}")
        self.add("")
        self.add(f"/** {_doc(who)}: the model's answer into the state, and the conversation cleared. */")
        self.add(f"async function {end}(state: {cls}): Promise<Update> {{")
        self.add(f"  const chat = state[{chat}]!;")
        out = [f"{lit(d.get('output_field') or '')}: chat.answer || \"\""]
        if d.get("steps_field"): out.append(f"{lit(d['steps_field'])}: chat.steps")
        self.add(f"  return asUpdate({{ {', '.join(out)}, {chat}: null }});")
        self.add("}")

    def browser_expr(self, info: dict, data: dict, args_expr: str) -> str:
        tool = data.get("tool") or ""
        binding = export_binding(data.get("url_binding"))
        target = data.get("target") if isinstance(data.get("target"), dict) else None
        targets = data.get("targets") if isinstance(data.get("targets"), dict) else None
        prepared = f"browserPrepare({lit(tool)}, {args_expr}, {lit(target)}, {lit(targets)}, state)"
        bound = f"bindBrowserUrl({lit(binding)}, {prepared}, state)"
        return f"await browserCall({lit(info.get('alias') or '')}, {lit(tool)}, {bound}, state)"

    @staticmethod
    def dataset_writes(d: dict) -> bool:
        """Whether an Agent node has a Dataset tool that may insert or upsert rows."""
        return any(isinstance(t, dict) and t.get("source") == "dataset"
                   and dataset_nodes.agent_writes(dataset_nodes.agent_binding(t)) for t in d.get("tools") or [])

    def agent_calls(self, d: dict, name: str, const: str, cls: str) -> None:
        """call_<agent>_tool(): what each of the Agent node's tools does."""
        self.add("")
        self.add("/** Runs the tool the model asked for with the model's arguments. */")
        self.add(f"async function call_{name}_tool(name: string, args: Record<string, unknown>, state: {cls}{', operationId?: string' if self.dataset_writes(d) else ''}): Promise<unknown> {{")
        for t in d.get("tools") or []:
            if not isinstance(t, dict): continue
            src, tname = t.get("source"), t.get("name") or ""
            self.add(f"  if (name === {lit(tname)}) {{")
            if src == "builtin":
                fn = t.get("function") or ""
                self.uses.add("agent_builtin")
                self.add(f"    // TODO: port the server's Python function {_doc(fn)} to TypeScript (the Python export has its source).")
                self.add(f"    throw new Error({lit(f'{fn} is a Python function of the Superstep server: not implemented in TS export')});")
            elif src == "dataset":
                binding = dataset_nodes.agent_binding(t)
                head = f"await datasetAgent({lit(t.get('dataset_id'))}, {lit(t.get('fields') or [])}, {lit(t.get('filter_ops') or {})}, {lit(t.get('limit', 10))}, args"
                if dataset_nodes.agent_writes(binding) or "aggregate_rows" in binding["operations"]:
                    writes = {key: binding[key] for key in ("operations", "write_fields", "key") if key in binding}
                    self.add(f"    return {head}, {lit(writes)}{', operationId' if self.dataset_writes(d) else ''});")
                else:
                    self.add(f"    return {head});")
            elif src == "storage":
                ops = list(t.get("operations") or ["list_files", "read_file"])
                self.add(f"    return await storageAgent({lit(self.storage_prefix(t))}, {lit(ops)}, args, {lit(name + ':' + tname)});")
            elif src == "knowledge":
                self.add(f"    return await retrieve({lit(self.kb_prefix(t))}, String(args.query || \"\"), {number(t.get('top_k'), int) or 4});")
            elif src == "mcp":
                info = t.get("_browser_export")
                if isinstance(info, dict):
                    self.add(f"    return {self.browser_expr(info, t, 'args')};")
                else:
                    call = "managedOperation" if t.get("_managed_export") else "callMcpTool"
                    self.add(f"    return await {self.mcp_call(t, call, lit(t.get('tool') or ''), 'args')};")
            elif src == "workflow":
                ref = t.get("workflow_id") or ""; inputs, outputs = agents.field_list(t.get("inputs")), agents.field_list(t.get("outputs"))
                if ref in self.built:
                    child, build = self.built[ref][0], self.built[ref][1]
                    self.add(f"    // the workflow \"{_doc(child.title)}\" as its own graph (in the studio: a child run). Inside this graph's run,")
                    self.add("    // a question for a person in it pauses this graph too.")
                    self.add(f"    const graph = {build}();")
                    self.add(f"    const input = Object.fromEntries(Object.entries(args).filter(([k]) => {lit(inputs)}.includes(k)));")
                    self.add("    const final = (await graph.invoke(input as Parameters<typeof graph.invoke>[0])) as Record<string, unknown>;")
                    self.add(f"    return Object.fromEntries({lit(outputs)}.map((k) => [k, final[k]]));")
                else:
                    self.add(f"    // TODO: the workflow {lit(ref)} was not found (deleted, or not shared with you).")
                    self.add(f"    throw new Error({lit(f'tool {tname}: the workflow {ref} was not found when this file was exported (deleted, or not shared with you)')});")
            elif src == "http":
                method, url, body = (t.get("method") or "GET").upper(), t.get("url") or "", t.get("body") or ""
                key = self.http_key(const, t)
                query = method == "GET" and "args" not in {r.field for r in refs(url) + refs(body)}
                self.add("    const values = { ...state, args };  // the templates read the arguments as {{state.args.<name>}}")
                self.add(f"    {'let' if query else 'const'} url = render({key}_URL, values);")
                if query:
                    self.add("    // the URL does not use the arguments: they go in the query string")
                    self.add("    const query = new URLSearchParams(Object.entries(args).map(([k, v]) => [k, toolText(v)])).toString();")
                    self.add("    if (query) url += (url.includes(\"?\") ? \"&\" : \"?\") + query;")
                send = "undefined"
                if not body and method in ("POST", "PUT", "PATCH"): send = "JSON.stringify(args)"  # no body template: the arguments
                elif method != "GET":
                    self.add(f"    const body = render({key}_BODY, values);")
                    send = "body || undefined"
                self.add(f"    return await httpRequest({lit(name + ':' + tname)}, {lit(method)}, url, {send.replace(' || undefined', '')});")
            else:
                self.add(f"    throw new Error({lit(f'unknown tool source {src!r}')});")
            self.add("  }")
        self.add("  throw new Error(`unknown tool ${name}`);")
        self.add("}")

