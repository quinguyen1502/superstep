# Getting started

!!! tip "Live demo"
    Try Superstep without installing anything at [superstep-demo.onrender.com](https://superstep-demo.onrender.com): click **Try the demo**. It runs on a free plan, so the first load may take about 30 s, data resets whenever the server sleeps, and changes are not saved. Code, HTTP and Send email nodes are off and models answer with a mock ([how the demo works](https://github.com/quinguyen1502/superstep/blob/main/docs/deploy/demo.md)).

Superstep has three parts:

| Part | What it is |
| --- | --- |
| **Frontend** | React, TypeScript and Vite. React Flow draws the canvas; the UI uses shadcn/ui on Tailwind v4 and ships in English and Vietnamese. |
| **API** | FastAPI. It stores workflows, compiles them into a LangGraph `StateGraph`, runs them, and streams events over WebSocket. |
| **Worker** | Runs queued jobs: API-triggered runs, schedules, recovered runs and webhook deliveries. By default it runs inside the API process. |

A workflow is JSON: a state schema, nodes, and edges. The editor writes that
JSON and the backend validates it on every save and every run.

```mermaid
flowchart LR
  UI[Browser editor] -- REST + WebSocket --> API[FastAPI]
  API --> DB[(SQLite or Postgres)]
  API -- jobs --> Q[(Memory or Redis)]
  Q --> W[Worker]
  API & W --> G[LangGraph StateGraph]
  G --> LLM[LLM providers]
  G --> T[HTTP tools · MCP · SMTP]
  G --> S[Docker sandbox]
```

## Where to go next

<div class="grid cards" markdown>

-   :material-download:{ .lg .middle } **Install**

    ---

    Local development with `./dev.sh`, or the full Compose stack.

    [:octicons-arrow-right-24: Install](install.md)

-   :material-vector-polyline:{ .lg .middle } **Quickstart**

    ---

    Build, run, approve and trigger a workflow over HTTP in ten minutes.

    [:octicons-arrow-right-24: Quickstart](quickstart.md)

-   :material-lightbulb-outline:{ .lg .middle } **Concepts**

    ---

    State, nodes, edges, runs, supersteps and checkpoints.

    [:octicons-arrow-right-24: Concepts](concepts.md)

</div>
