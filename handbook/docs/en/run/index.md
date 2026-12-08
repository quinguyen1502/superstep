# Run

For a custom client of a published chat, see [Chat API](chat-api.md) and
[Third-party authentication](chat-third-party-auth.md).

Use [React chat toolkit](chat-react.md) for components or [Chat widget](chat-widget.md) for a bubble on your website.

A workflow runs in six ways. All of them go through the same engine,
produce the same trace, and appear in the run history (**Run → View all**).

| Started by | How | Badge in History |
| --- | --- | --- |
| The editor | **Run**, **Step** or **Run to here**, over `/ws/run` | — |
| Another service | `POST /api/hooks/workflows/{wid}/runs` with a workflow token | **API** |
| An MCP client | The workflow's `run_...` tool at `/mcp`, with a workflow token | **API** |
| A timetable | A cron schedule on the workflow | **Schedule** |
| A chat message | A command word to your Slack app or Telegram bot | **Chat** |
| A person resuming | Approve, reject or answer a waiting Human node | — |

<div class="grid cards" markdown>

-   :material-chart-gantt:{ .lg .middle } **[Runs and traces](traces.md)**

    ---

    The Logs timeline, stepping, cancel, limits and cost.

-   :material-account-check:{ .lg .middle } **[Human approval](human-approval.md)**

    ---

    Waiting runs, notifications and chat approvals.

-   :material-robot-happy-outline:{ .lg .middle } **[AI review of approvals](ai-review.md)**

    ---

    Suggested answers, automatic approval rules, daily caps and kill switches.

-   :material-api:{ .lg .middle } **[API triggers and webhooks](api-triggers.md)**

    ---

    Tokens, sync and async runs, signed callbacks, workers.

-   :material-code-json:{ .lg .middle } **[Public API and SDKs](public-api.md)**

    ---

    Python and TypeScript clients for workflows, Dataset reads/writes and schedules.

-   :material-server-network:{ .lg .middle } **[LangGraph-compatible API](agent-server-api.md)**

    ---

    Call published workflows through standard LangGraph Agent Server endpoints.

-   :material-tools:{ .lg .middle } **[Workflows as MCP tools](mcp-server.md)**

    ---

    Claude Desktop, Cursor and other agents call the workflow as a tool.

-   :material-calendar-clock:{ .lg .middle } **[Schedules](schedules.md)**

    ---

    Cron, time zones and missed times.

-   :material-message-text-outline:{ .lg .middle } **[Chat triggers](chat-triggers.md)**

    ---

    A message to the Slack app or Telegram bot starts a run; the bot answers.

-   :material-currency-usd:{ .lg .middle } **[Telegram expense workflow](telegram-expenses.md)**

    ---

    End-to-end sample combining Telegram admission, fallback models and Sheets writes.

-   :material-chat-processing-outline:{ .lg .middle } **[Chat](chat.md)**

    ---

    Chat with a workflow in the studio, with memory and its steps.

-   :material-api:{ .lg .middle } **[Chat API](chat-api.md)**

    ---

    Versioned HTTP and typed WebSocket contracts for custom chat clients.

-   :material-react:{ .lg .middle } **[React chat toolkit](chat-react.md)**

    ---

    Composable `useChat` hooks and Studio-matched components from `@superstep/react`.

-   :material-message-badge-outline:{ .lg .middle } **[Chat widget](chat-widget.md)**

    ---

    Drop-in programmable bubble and `window.Superstep` events for any website.

-   :material-cellphone-link:{ .lg .middle } **[Chat in a native app](chat-native-webview.md)**

    ---

    Pass short-lived chat tokens into iOS, Android and React Native WebViews.

-   :material-shield-key-outline:{ .lg .middle } **[Third-party chat auth](chat-third-party-auth.md)**

    ---

    Mint per-user chat tokens from your app backend using chat app keys.

-   :material-flask-outline:{ .lg .middle } **[Workflow tests](tests.md)**

    ---

    Test cases, Run all, comparison with earlier versions.

</div>
