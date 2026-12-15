# Export to Python & TypeScript

The **Code** tab in the editor shows the workflow as one LangGraph Python file:
the state, one function per node, and the graph built from them. Use it to see
how a graph on the canvas is written in code, or to carry a prototype into your
own project. It can also write the graph as LangGraph.js TypeScript: see
[TypeScript (LangGraph.js)](#typescript-langgraphjs).

![The Code tab with the Manager approval node selected](../images/code-tab.png)

## Open the code

- Open the **Code** tab in the bottom panel, or choose **View as code** in the
  **⋯** menu or the command palette (++ctrl+k++).
- The tab shows the **latest saved version**. Unsaved changes are marked and
  appear after **Save**.
- Select a node on the canvas: its code is highlighted and scrolled into view.
  Start and End point at their `START` and `END` edges.
- **Copy** puts the whole file on the clipboard; **Download .py** saves it,
  named after the workflow.
- Anyone who can open the workflow can see its code. Imported LangGraph
  repositories are code already and have no Code tab.

## Run the file

```bash
pip install langgraph
python leave_request.py
```

The file needs nothing from Superstep. It runs the example input (the first
test case's input when the workflow has one) and prints what each node
returned, then the final state:

```text
[read_the_request] {"details": "[mock:gpt-4o-mini] Answer: I'd like leave ..."}
>> manager_approval: approved
[manager_approval] {"decision": "approved"}
(e-mail not sent) to bo@example.com: Your leave request: approved
...
Final state: {...}
```

- **Models.** LLM nodes use an offline mock by default: no API key, no cost,
  the same answers every time. To call a real model, install LangChain and a
  provider package and name the provider:

    ```bash
    pip install langchain langchain-openai
    export LLM_PROVIDER=openai OPENAI_API_KEY=sk-...
    ```

    `LLM_PROVIDER` is any provider `init_chat_model` knows (`openai`,
    `anthropic`, `ollama`, …); the node's model name is used as written.
- **Human nodes and approvals.** `EXAMPLE_ANSWERS` holds the answers from the
  first test case, also for an Agent node's tool approvals. When a node has no
  answer left, the file asks on the terminal.
- **Code nodes** run as written, in your Python process, without the studio's
  sandbox. Read them before running a file someone else shared.

## From the canvas to the code

| Canvas | Code |
| --- | --- |
| State fields | `class State(TypedDict, total=False)`; a reducer is `Annotated[type, reducer]` |
| Start and End | `START` and `END` in the edges |
| LLM | `render(PROMPT, state)`, then `call_llm(prompt, model)` |
| Condition | a node that changes nothing, and `add_conditional_edges` with a router function and a label → node map |
| Human | `interrupt(...)` pauses the run; `Command(resume=answer)` continues it |
| Per-node model credential | `LLM_CRED_<n>`: one slot per Studio credential, shared by the nodes that use it. Set `LLM_CRED_<n>_PROVIDER`, `LLM_CRED_<n>_API_KEY` and, when the provider needs it, `LLM_CRED_<n>_BASE_URL`. An unset slot provider keeps `LLM_PROVIDER`, and the offline mock when that is unset too. A set slot provider with no key stops the run and names `LLM_CRED_<n>_API_KEY`. The credential id is not written |
| Human channel, deadline and AI review | `notify_approval`, `wait_approval` and, when a policy is set, `review_approval`. Slack, Teams and a generic channel use `APPROVAL_<KIND>_WEBHOOK_URL` (JSON `{"text": ...}`); Telegram uses `APPROVAL_TELEGRAM_BOT_TOKEN` and `APPROVAL_TELEGRAM_CHAT_ID`. The decision is still the local answer. A deadline waits, reminds at most five times, then approves, rejects, or waits once more and rejects. Suggest mode never answers. Auto mode approves only when the judge says approve with enough confidence; a reject rule rejects. Low confidence, a judge reject, an error, a missing key and the daily cap ask a person. Approvers, escalation addresses and credential ids are not written |
| Managed connection | `managed_operation(tool, arguments, prefix, adapter)` reads JSON from `MANAGED_<n>_SETTINGS` and `MANAGED_<n>_SECRETS`. The host is resolved once and pinned; redirects are not followed. The same arguments return the stored result; different arguments conflict; an unknown outcome is not retried (`SUPERSTEP_MANAGED_STATE`). Not configured: offline a dry run; with `LLM_PROVIDER` set the run stops and names the variables. A step with no adapter still raises the placeholder |
| LLM with a fallback model | `call_llm_fallback(prompt, model, fallback)`: the fallback model once, only when the primary is unreachable, answers HTTP 5xx or is not found (404); `LLM_FALLBACK_PROVIDER` picks its provider (default `LLM_PROVIDER`). Offline only the primary mock answers; a node that sends attachments uses `call_llm_files_fallback`, which gives the fallback model the same files |
| Agent | an entry, a model and a tool function with two routers, and an end function; `interrupt(...)` before a tool that needs approval |
| Join | a node, and `add_edge([branch, branch], join)`: it runs once all branches finished |
| For each | a loop position field and a router that returns `each` or `done` |
| Decision | `decide(text, question)` for each question |
| Subgraph | the child workflow as its own graph, `build_<child>()`, added as a node |
| Tool: function | the function's code, copied in |
| Tool: HTTP | `http_request(...)` with `httpx`: http(s) only, private addresses refused unless `STUDIO_HTTP_TOOL_ALLOW_PRIVATE=1`, no redirects, `user:pass@` as Basic auth, an `Idempotency-Key` per run and request (`SUPERSTEP_RUN_ID`). As in the studio, the host is resolved once and the request connects to that checked address; the Host header, TLS SNI and certificate check keep the name |
| Tool: Code | the node's code, inside the node function |
| MCP (node and Agent MCP tool) | `call_mcp_tool(prefix, tool, arguments)`: a real MCP call over Streamable HTTP (`initialize`, `tools/call`), as the studio makes it. Each server gets a prefix `MCP_SERVER_<n>` (nodes on the same server share it; the server id is not written); set `<PREFIX>_URL` and, if needed, `<PREFIX>_HEADERS` (a JSON object, for example an `Authorization` header). The URL is your configuration and is called as given, without redirects; stdio servers are not supported. Not configured: offline it returns `None` and prints `(offline mock) …`; with `LLM_PROVIDER` set it stops the run naming the variable |
| Retriever (node and Agent knowledge tool) | `retrieve(prefix, query, top_k)` asks your Superstep server's knowledge base search (`POST /api/knowledge-bases/<id>/search`), so chunks and scores are the studio's. Each knowledge base gets a prefix `KNOWLEDGE_BASE_<n>` (its id is not written); set `SUPERSTEP_URL`, `SUPERSTEP_TOKEN` (a Bearer token of a user who can read it) and `<PREFIX>_ID`. A studio error (for example `KB_NOT_FOUND`) stops the run. Not configured: offline an empty list and `(offline mock) …`; with `LLM_PROVIDER` set the run stops naming the variables |
| Storage (Storage node, LLM attachment, Agent tool) | `storage_call`, `storage_read_attachment`, `storage_agent` call your Superstep server's Public v1 Storage API (`/api/v1/storage/collections/<id>/files`). Collections get numbered prefixes `STORAGE_COLLECTION_<n>` and static files get `STORAGE_FILE_<m>_ID` (raw Studio ids are not written); set `SUPERSTEP_URL`, `<PREFIX>_ID`, `<PREFIX>_TOKEN` (`sttok_`), and static `STORAGE_FILE_<m>_ID` names. Enforces `.txt`/`.csv`/`.md`/`.json` bounds and redacts `content` from Agent `steps`. Offline unconfigured returns a mock result; `LLM_PROVIDER` set without configuration raises naming the missing variables |
| Send email | `send_email(message)`, as in the studio: a node with an SMTP credential in the studio sends, one without makes a dry run. Sending uses `smtplib` and environment variables only: `SMTP_HOST`, `SMTP_FROM`, optional `SMTP_PORT`, `SMTP_SECURITY` (`starttls`, the default and required; `ssl`; `none`), `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_NAME`. The host is resolved once and connected to by that address; private addresses need `STUDIO_SMTP_ALLOW_PRIVATE=1`. Bcc stays out of the headers; the same run and message keep the same `Message-ID`. Not configured: offline a dry run with `(offline mock) …`; with `LLM_PROVIDER` set the run stops naming the variables |
| Note | a comment |
| Retry, cache, input fields | `RetryPolicy`, `CachePolicy`, `input_schema` on `add_node` |
| Timeout | a comment: LangGraph cannot stop a node that blocks |

Node functions are named after their labels (`Read the request` →
`read_the_request`). A name that clashes with a state field or a Python name
gets `_node`, for example `decision_node`.

### State and reducers

```python
class State(TypedDict, total=False):
    feedback: list
    item: str
    labelled: Annotated[list, append_items]
    report: str
    sent: dict
    loop_each_piece_of_feedback: int  # loop position of a For each node
```

From the Customer feedback digest template. A node returns only the fields it
changes, and LangGraph merges them into the state. A field without a reducer is
replaced; `labelled` collects one label per piece of feedback.

### A Condition

From the Router template:

```python
def route_route(state: State) -> str:
    """The branch to take after "Route": the edge label that state["intent"] names."""
    value = state.get("intent")
    ...
    label = pick_branch(value, ["billing", "technical", "other"])
    return "other" if label is None else label


builder.add_conditional_edges("route", route_route, {"billing": "billing_answer", "technical": "technical_answer", "other": "general_answer"})
```

### A Human node

From the Leave request template:

```python
def manager_approval(state: State) -> dict:
    answer = interrupt({"node": "manager_approval", "question": render(MANAGER_APPROVAL_PROMPT, state)})
    return {"decision": answer}
```

`interrupt()` stops the run and hands the question to the caller. The graph is
compiled with a checkpointer (`MemorySaver`), so `main()` can resume it with
`graph.stream(Command(resume="approved"), config)`. The node then runs again
from the top, and `interrupt()` returns the answer.

### An Agent node

From the Support agent template. The Agent node is written as the studio runs
it: one function per step, and the conversation in a state field
(`agent_support_agent`) that the end function clears.

```python
builder.add_edge("support_agent", "support_agent_model")
builder.add_conditional_edges("support_agent_model", route_support_agent_model, {"tool": "support_agent_tool", "done": "support_agent_end"})
builder.add_conditional_edges("support_agent_tool", route_support_agent_tool, {"tool": "support_agent_tool", "model": "support_agent_model"})
```

- `support_agent_model` calls `call_agent(messages, tools, model)`: the mock,
  or with `LLM_PROVIDER` set a LangChain chat model with `bind_tools`.
- `support_agent_tool` runs the waiting tool calls. When `SUPPORT_AGENT_PARALLEL`
  is on they run together, up to `wave_cap()` (4, or `STUDIO_AGENT_PARALLEL_TOOLS`
  when that is 1–8), and the results go back in the model's order. When it is
  off they run one after another. A tool in `SUPPORT_AGENT_NEEDS_APPROVAL` runs
  on its own and asks first with `interrupt()`; "approved" runs it, any other
  answer is told to the model as the reason. A call that fails becomes that
  call's result. The other calls of the batch still finish.
- `SUPPORT_AGENT_TOOLS` holds each tool's name, description and JSON Schema,
  and `SUPPORT_AGENT_MAX_ROUNDS` the limit.

The file does not use `create_react_agent`: it cannot ask before one tool
only, and it would not write the rounds and steps the studio writes.

A [workflow tool](agent.md#workflows-as-tools) (from the Support team
template) calls the other workflow's own graph, written once in the same file:

```python
def call_supervisor_tool(name: str, args: dict, state: State) -> Any:
    if name == "order_desk":
        final = build_order_desk().invoke({k: args[k] for k in ["message"] if k in args})
        return {k: final.get(k) for k in ["answer"]}
```

In the studio the call is a child run; in the file the child graph runs inside
the tool step, and an `interrupt()` in it pauses the whole graph.

### A Subgraph

```python
def build_review_step():
    builder = StateGraph(ReviewStepState)
    ...
    return builder.compile()


builder.add_node("review", build_review_step())  # a compiled graph is a node of another graph
```

The subgraph has its own state class and shares fields with the parent by name.

## TypeScript (LangGraph.js)

Pick **TypeScript** in the language menu of the Code tab to get the same graph as
one [LangGraph.js](https://langchain-ai.github.io/langgraphjs/) file. The menu
remembers your choice; **Download .ts** saves the file.

```bash
deno run --allow-env --allow-read --allow-sys=homedir leave_request.ts
```

`--allow-sys=homedir` lets LangSmith locate its optional profile configuration.

The packages are `npm:` imports (`npm:@langchain/langgraph@^1.5`), so Deno
fetches them on the first run and `deno check` type-checks the file. For Node,
drop the `npm:` prefixes and versions, run `npm i @langchain/langgraph
@langchain/core`, then `npx tsx leave_request.ts`.

| Canvas | TypeScript |
| --- | --- |
| State fields | `Annotation.Root({...})`; a reducer is `Annotation({ reducer, default })` |
| LLM | `render(PROMPT, state)`, then `callLlm(prompt, model)`: the mock, or `initChatModel` when `LLM_PROVIDER` is set |
| Condition, For each | `addConditionalEdges` with a router function |
| Human | `interrupt(...)`; `new Command({ resume })` continues the run |
| Per-node model credential | `LLM_CRED_<n>` on `callLlm`, `callLlmFallback`, `callAgent` and `decide`, with the same slot rules as the Python file |
| Human channel, deadline and AI review | `notifyApproval`, `waitApproval` and `reviewApproval`, with the same channel, deadline and AI-review rules as the Python file |
| Managed connection | `managedOperation(tool, args, prefix, adapter)`, with the same `MANAGED_<n>_SETTINGS` and `MANAGED_<n>_SECRETS` rules as the Python file. A step with no adapter still throws the placeholder |
| Join | `addEdge([branch, branch], join)` |
| Decision | `decide(text, question)` for each question |
| Subgraph | `build_<child>()`, a compiled graph added as a node |
| Tool: Code in TypeScript | the node's code as written; its imports move to the top of the file |
| Tool: Code in Python | a stub that throws `not implemented in TS export`: port it |
| Tool: function | a stub that throws: the function is Python on the server |
| Tool: HTTP | `httpRequest(...)` with `node:http`/`node:https` (supported by Node and Deno), with the same safeguards as the Python file; run Deno with `--allow-net` |
| MCP | `callMcpTool(prefix, tool, args)` with `fetch`, configured and behaving as in the Python file |
| Retriever | `retrieve(prefix, query, topK)` with `fetch`, configured and behaving as in the Python file |
| Send email | `sendEmail(message)` with `nodemailer` (`npm:nodemailer@^6`, loaded only when it sends), configured and behaving as in the Python file |
| LLM with a fallback model | `callLlmFallback`, with the same rules as the Python file |
| Agent | the entry, model, tool and end steps, as in the Python file; `callAgent` is the mock, or `initChatModel` with `bindTools` when `LLM_PROVIDER` is set. Built-in tools are stubs that throw |
| Retry, cache, input fields, timeout | `retryPolicy`, `cachePolicy`, `input`, `timeout` on `addNode` |

API keys and other settings are read from environment variables
(`LLM_PROVIDER`, `OPENAI_API_KEY`, …), never written in the file. A node that
nothing connects to Start is left out, with a comment: LangGraph.js refuses
unreachable nodes. The Python file has the same kind of stub for TypeScript Code
nodes (`NotImplementedError`).

## A project for langgraph dev and LangSmith Studio

**Project .zip** (next to **Download**) saves the export as a small LangGraph
project that the [LangGraph CLI](https://docs.langchain.com/langsmith/cli) runs
with `langgraph dev`, so the graph opens in
[LangSmith Studio](https://docs.langchain.com/langsmith/studio). The zip has one
folder:

| File | What it is |
| --- | --- |
| `agent.py` / `agent.ts` | The exported file, plus `graph = build_graph()` at the end: the graph the server loads |
| `langgraph.json` | The CLI configuration: `graphs` maps the workflow name to `./agent.py:graph`, `env` is `.env` |
| `requirements.txt`, `pyproject.toml` | Python: `langgraph` and the third-party imports of Code nodes |
| `package.json`, `tsconfig.json` | TypeScript: `@langchain/langgraph`, `@langchain/core`, `langchain`, and `@langchain/langgraph-cli` with `npm run dev` |
| `.env.example` | The environment variables the graph reads, model keys and LangSmith tracing |
| `README.md` | How to run it |

Python:

```bash
unzip leave-request-python.zip && cd leave-request
pip install -U "langgraph-cli[inmem]" -r requirements.txt
cp .env.example .env
langgraph dev
```

TypeScript (Node 20 or later, Node 22.13 or later for Dataset projects):

```bash
unzip leave-request-typescript.zip && cd leave-request
npm install
cp .env.example .env
npm run dev
```

For projects that use Datasets, fill in the bindings in `.env.example` and
export those settings in your shell. Run `python agent.py --setup-datasets` or
`npx tsx agent.ts --setup-datasets` for SQLite or PostgreSQL before starting the
server. For Formula and linked snapshots, follow
[Dataset export setup](datasets.md#workflows-and-export).

The server listens on `http://localhost:2024` and prints the Studio link
(`https://smith.langchain.com/studio/?baseUrl=http://localhost:2024`). The
local server and its API work without an account; Studio itself needs a
LangSmith sign-in. Any LangGraph client can call the server, for example the
Python SDK:

```python
from langgraph_sdk import get_client

client = get_client(url="http://localhost:2024")
assistant = (await client.assistants.search())[0]
thread = await client.threads.create()
print(await client.runs.wait(thread["thread_id"], assistant["assistant_id"], input={"message": "Hi"}))
```

The project differs from the single file in three small ways: the graph is
compiled without a checkpointer (the server adds its own, so a Human node's
`interrupt()` pauses the thread and Studio resumes it), the TypeScript imports
are plain package names instead of Deno `npm:` specifiers, and the TypeScript
example runs only with `npm run example`, not when the server imports the file.
`scripts/langgraph_dev_smoke.py python|typescript` exports the example
workflow, starts `langgraph dev` on it and calls it with the SDK.

## What is not in the file

- Credential ids and secret values, SMTP passwords, knowledge-base ids, MCP server ids and secrets,
  approval targets, approvers and escalation addresses. Slot names, the channel kind, deadline timing
  and the review policy (without the judge credential or the judge instructions) are written; the values stay in the environment.
- Studio features around a run: the trace, run history, recovery after a
  restart, cost tracking and node timeouts. A channel notice, a deadline and AI
  review run in the exported file from environment variables; they are not the studio's approval service.
- MCP server addresses, the Superstep URL and token, SMTP settings, and managed-connection
  settings and secrets: you set them as environment variables. Without them, offline the MCP, Retriever,
  Send email and managed calls return an empty result, nothing, a dry run, or the message that would have
  been sent, and say so on stderr. With `LLM_PROVIDER` set they raise (Python) or
  throw (TypeScript), so a real run never treats a missing service as done.
- A subgraph, workflow tool or function that was missing at export time: its
  node or tool fails with an error naming it when the run reaches it.

Two results can differ from the studio: a Decision node with a real model asks
the LLM instead of TypeSafe Jev, and a field with a reducer that a subgraph also
writes is combined again when the subgraph returns.

## API

`GET /api/workflows/{wid}/python` returns the code, the file name, the version
and the line ranges of each node; `GET /api/workflows/{wid}/export/python`
downloads the file and `GET /api/workflows/{wid}/export/{language}/project` the
project zip. All take `?version=n` and `?language=python|typescript`
(`GET /api/workflows/{wid}/code` and `/export/typescript` are the same with a
neutral name). See the
[HTTP API](../reference/api.md).
