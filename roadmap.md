# Roadmap

Phases accepted by the owner on 2026-10-16 (DEC-0007, supersedes the P0/P1/P2 bands of DEC-0004). Task IDs follow phase order; old IDs are mapped in the Renumbering Map in DEC-0007.

## MVP baseline (done)

- REQ-0001 MVP baseline — implemented and verified (see DISC-0001)

## Phase 1 — Feasibility (login, workflow list, simple core)

Status as of 2026-10-17: all Phase 1 work is in `develop` (it was the base of the merged stack #11–#25). The original PRs #1 and #4–#10 still target `main`/stacked branches and stay open, because `main` is not touched.

| # | Task | Title | Status | PR | Branch base |
|---|---|---|---|---|---|
| 1 | TASK-0001 | Confirm project context and technical baseline | done (in `develop`) | (on `main`) | — |
| 2 | TASK-0002 | CI + Factory deps/verify unblock | done (in `develop`) | [#1](https://github.com/quinguyen1502/langgraph-studio/pull/1) | `main` |
| 3 | TASK-0003 | Harden auth/login and workflow list | done (in `develop`) | [#5](https://github.com/quinguyen1502/langgraph-studio/pull/5) | #4 branch (+ merges #1) |
| 4 | TASK-0004 | Review and harden core MVP compiler, runtime and run API | done (in `develop`) | [#7](https://github.com/quinguyen1502/langgraph-studio/pull/7) (plan: [#3](https://github.com/quinguyen1502/langgraph-studio/pull/3)) | #6 branch |
| 5 | TASK-0005 | Real LLM providers with per-workflow credentials | done (in `develop`) | [#9](https://github.com/quinguyen1502/langgraph-studio/pull/9) (replaces [#2](https://github.com/quinguyen1502/langgraph-studio/pull/2)) | #8 branch |
| 6 | TASK-0016 | Run trace timeline UI | done (in `develop`) | [#6](https://github.com/quinguyen1502/langgraph-studio/pull/6) | #5 branch |
| 7 | TASK-0017 | Restructure backend into layers (SQLAlchemy + Alembic) | done (in `develop`) | [#8](https://github.com/quinguyen1502/langgraph-studio/pull/8) | #7 branch |
| 8 | TASK-0018 | API envelope, English error codes, frontend i18n (en/vi) | done (in `develop`) | [#10](https://github.com/quinguyen1502/langgraph-studio/pull/10) | #9 branch |
| — | (re-plan) | Phases + task renumbering (DEC-0007) | — | [#4](https://github.com/quinguyen1502/langgraph-studio/pull/4) | `main` |

**Merge order:** #4 → #1 → #3 → #5 → #6 → #7 → #8 (TASK-0017) → #9 (TASK-0005) → #10 (TASK-0018). PR #2 is superseded by #9 (same feature on the layered backend) and can be closed without merging. After each merge, retarget the next stacked PR to `main`. PR #3 (TASK-0004 plan only) is superseded by #7 and can be closed once #7 merges, or merged first; its files are identical on #7.

## Phase 2 — Usable

Phase 2, Phase 3, and Phase 4 are done and merged into `develop`.

- TASK-0006 Human-in-the-loop (REQ-0003): **done** — merged into `develop` 2026-10-17
- TASK-0007 API / webhook trigger (REQ-0004): **done** — merged into `develop` 2026-10-17
- TASK-0008 Workflow versioning (REQ-0005): **done** — merged into `develop` 2026-10-17
- TASK-0009 Postgres + Redis + Docker Compose (REQ-0008): **done** — merged into `develop` 2026-10-17
- TASK-0010 Observability (REQ-0010): **done** — merged into `develop` 2026-10-17
- TASK-0019 Phase-2 hardening (open issues of TASK-0006/7/8/9/10): **done** — merged into `develop` 2026-10-17
- TASK-0020 Deferred hardening (notifications, webhook delivery log/retry/rotation, checkpoint recovery, lease reaper, live spans + OTel metrics): **done** — merged into `develop` 2026-10-17
- TASK-0021 Effectively-once side effects (idempotency keys, node ledger, fencing), fan-out/imported checkpoints, lost-span export, live notifications + preferences: **done** — merged into `develop` 2026-10-17
- TASK-0022 Human-in-the-loop approval through external channels (Slack, Telegram; adapter interface for WhatsApp/Teams/e-mail later): **done** — merged into `develop` 2026-10-17. Follow-up commits on the same PR: verified identities (one-time code by bot DM), org-wide admin channels, en/vi chat texts, API `callback_url` after a channel resume, several Slack workspaces per owner (team_id routing), callback rate limits; then per-workspace identities, a DB-enforced single verified owner, one idempotent callback path for every resume source, `STUDIO_TRUSTED_PROXIES`, and a Settings page (`/settings/channels|accounts|audit`) replacing the dialog

## Phase 3 — Advanced

- TASK-0011 Subgraphs and parallel branches (REQ-0006): **done** — merged into `develop` 2026-10-17 (PR #21)
- TASK-0012 RAG node (REQ-0007): **done** — merged into `develop` 2026-10-17 (PR #22)
- TASK-0013 MCP tools (REQ-0011): **done** — merged into `develop` 2026-10-17 (PR #23)
- TASK-0014 RBAC and sharing (REQ-0012): **done** — merged into `develop` 2026-10-17 (PR #24)
- TASK-0029 Phase 3 hardening (teams, ownership transfer, audit log, user deletion, org-resource policy, subgraph leftovers; DEC-0024): **done** — merged into `develop` 2026-10-17 (PR #25). Slack Enterprise Grid stays out of scope.

## Phase 4 — Last

- TASK-0015 Repo import hardening + container sandbox (REQ-0009). **done** — merged into `develop` 2026-10-18 (PR #33). The import feature stays **experimental**; `STUDIO_ENABLE_IMPORT` defaults off. Docker sandbox when the flag is on. REQ-0009 is Implemented (owner accepted Docker on 2026-10-18).

## Phase 5 — Editor UX

Added on 2026-10-17 at the owner's request. Status: done (PRs #26–#31 merged into develop on 2026-10-17).

- TASK-0023 Editor hotkeys and shortcut cheatsheet (REQ-0013) — done, DEC-0026
- TASK-0024 Editor undo and redo history (REQ-0014), after TASK-0023 — done, DEC-0027
- TASK-0025 Workflow template library: starter templates, save as template, import/export (REQ-0015) — done, DEC-0028
- TASK-0026 Copy, paste and duplicate nodes (REQ-0016) — done, DEC-0029
- TASK-0027 Auto-layout for the workflow canvas (REQ-0017) — done, DEC-0030
- TASK-0028 Command palette (REQ-0018) — done, DEC-0031


## LLM providers

- TASK-0030 Local and routed LLM providers: Ollama, LM Studio, generic OpenAI-compatible (vLLM / llama.cpp / LocalAI), OpenRouter; provider registry, model list, test connection (DEC-0032, Accepted 2026-10-18): **done** — PR #32 merged into `develop` (migrations 0024_credential_headers, 0025_kb_dims).

## Node execution settings

- TASK-0031 Per-node retry, timeout, and cache (REQ-0019, Implemented 2026-10-18): **done** — PR [#34](https://github.com/quinguyen1502/langgraph-studio/pull/34). REV-0030, QA-0030.

## Editor polish

- TASK-0032 Editor polish and bilingual README (REQ-0020, Implemented 2026-10-18): **done** — PR [#35](https://github.com/quinguyen1502/langgraph-studio/pull/35). REV-0031, QA-0031.

## Delivery records

- TASK-0033 Align requirement status and the integration branch (REQ-0021, Implemented 2026-10-18): **done** — PR [#36](https://github.com/quinguyen1502/langgraph-studio/pull/36). DEC-0033 supersedes DEC-0002. REV-0032, QA-0032.
- TASK-0034 JSON fold tooltip and `spliceNode` tests (REQ-0022, Implemented 2026-10-18): **done** — PR [#37](https://github.com/quinguyen1502/langgraph-studio/pull/37). REV-0033, QA-0033.

## Node input

- TASK-0035 Per-node input fields (REQ-0023, Implemented 2026-10-18): **done** — PR [#38](https://github.com/quinguyen1502/langgraph-studio/pull/38). REV-0034, QA-0034.

## Run one step

- TASK-0036 Run one superstep, or until a chosen node, then pause (REQ-0024, Approved 2026-10-18): **done** — PR [#39](https://github.com/quinguyen1502/langgraph-studio/pull/39) merged into `develop` 2026-10-18. REV-0035, QA-0035. Independent of TASK-0037.

## Canvas note

- TASK-0037 Sticky note on the flowchart (REQ-0025, Approved 2026-10-18): **done** — PR [#40](https://github.com/quinguyen1502/langgraph-studio/pull/40) merged into `develop` 2026-10-18. REV-0036, QA-0036. Independent of TASK-0036.

## Editor panels

- TASK-0038 Drag to resize the palette, the config panel, and the run panel (REQ-0026, Implemented 2026-10-18): **done** — PR [#41](https://github.com/quinguyen1502/langgraph-studio/pull/41) merged into `develop` 2026-10-18. REV-0037, QA-0037.

## Review hardening

- TASK-0039 Fixes from the 2026-10-18 project review: HTTP Tool SSRF guard, Condition matching, macOS Playwright, editor header at 1280px, records, CORS, log redaction, lazy routes (REQ-0027, Implemented 2026-10-18): **done** — PR [#42](https://github.com/quinguyen1502/langgraph-studio/pull/42) merged into `develop` 2026-10-18. REV-0038, QA-0038.

## Editor maintenance

- TASK-0040 Split `Editor.tsx` into `components/editor/` and clear the React hook oxlint warnings (REQ-0028, Implemented 2026-10-18): **done**. REV-0039, QA-0039. Merged (PR #43).
- TASK-0041 Template editor with state field chips for node message fields (REQ-0029, Implemented 2026-10-18), with the editor header overlap and `sm` button icon offset: **done**. REV-0040, QA-0040. Merged (PR #44).
- TASK-0042 Commit `.claude/launch.json` (backend and frontend dev servers for the Claude app preview): **done**. Merged (PR #45).
- TASK-0043 Template insert menu focus and vendor chunks (REQ-0030, Implemented 2026-10-18): **done**. REV-0041, QA-0041. Merged (PR #47).
- TASK-0044 Template paths and filters (REQ-0031, DEC-0034, Implemented 2026-10-18): **done**. REV-0042, QA-0042. Merged (PR #48).

## Sign-in hardening

- TASK-0045 Sign-in lockout, password reset links, HttpOnly session cookie, no demo account in production (REQ-0032, DEC-0035, Implemented 2026-10-18): **done**. REV-0043, QA-0043. Merged (PR #49).

## Scheduled runs

- TASK-0046 Cron schedules for workflow runs (REQ-0033, DEC-0036, Implemented 2026-10-19): **done**. REV-0044, QA-0044. Merged (PR #50).

## More approval channels

- TASK-0047 WhatsApp buttons, e-mail and Teams links to /approve (REQ-0034, DEC-0037, Implemented 2026-10-19): **done**. REV-0045, QA-0045. Merged (PR #51).

## Records

- TASK-0048 Close the open questions of REQ-0001, 0002, 0003, 0004, 0008 and 0010; accept DEC-0006; DEC-0033 addendum on release merges to main: **done**. Merged (PR #52).

## Loops

- TASK-0049 For each node: run a branch once per list item, one at a time (REQ-0035, DEC-0038, Implemented 2026-10-19): **done**. REV-0046, QA-0046. Merged (PR #54).

## Decision models

- TASK-0050 Decision (Jev) node: typed questions to TypeSafe System One, answers to state (REQ-0036, DEC-0039, Implemented 2026-10-19): **done**. REV-0047, QA-0047. Merged (PR #55).

## E-mail

- TASK-0051 SMTP credentials and Send email node: dry run without a credential, effectively-once sending, hourly recipient quota (REQ-0037, DEC-0040, Implemented 2026-10-19): **done**. REV-0048, QA-0048. Merged (PR #56).

## Accounts

- TASK-0052 Profile page and self-service password change (REQ-0038): **merged** (PR #58, REV-0049, QA-0049).

## Code nodes

REQ-0039, Accepted and Implemented 2026-10-19; CLAR-0001 answered; DEC-0041 Accepted 2026-10-19; tasks approved by the owner.

- TASK-0053 Code mode runtime: Docker sandbox with no network, `studio-code` image, node mode and validation. **merged** (PR #61, REV-0050, QA-0050). Independent of TASK-0054.
- TASK-0054 `code.write` permission, checked on every path that writes a graph. **merged** (PR #62, REV-0051, QA-0051). Independent of TASK-0053.
- TASK-0055 Editor: Python code field, Test with sample state, trace output. **merged** (PR #63, REV-0052, QA-0052). After TASK-0053 and TASK-0054.
- TASK-0056 Host subprocess runtime and the eight "not isolated" warnings. **merged** (PR #64, REV-0053, QA-0053). After TASK-0053 and TASK-0055.

## Documentation

- Handbook on Zensical (English and Vietnamese sites from one page tree), a platform-style README, and a 70 s quickstart video recorded from the UI by `frontend/e2e/quickstart.spec.ts` (`handbook/`, `scripts/promo/`): **merged** (PR #65).

## Rename

- TASK-0058 Rename the product to **Superstep** (UI, backend strings, Compose, handbook, video, README), keeping v0.1.0 installs working: **merged** (PR #69, plan PR #68, REV-0054, QA-0054); released to `main` in PR #70. The owner renamed the repository on 2026-10-20 and chose not to redirect the old docs URL, so the redirect files were removed.
- TASK-0059 Never drop the history write of a cancelled run (flaky Postgres CI: `test_disconnect_cancels_run`, `test_timeout`, approval callback): **merged** (PR #73, REV-0055, QA-0055). The Postgres CI job passed 4 consecutive runs before the merge.
- TASK-0060 Clear the run bus entry of a run cancelled while the loop shuts down (REV-0055 follow-up): **merged** (PR #76, REV-0056, QA-0056).
- TASK-0061 Center the search icon and clear button in search boxes (owner report): **merged** (PR #77).
- TASK-0062 Docs tell readers to sign up instead of using the demo account (owner request): **merged** (PR #80).

## Channel templates and logos

REQ-0040, Accepted 2026-10-20 (the owner chose brand colours and 8 templates), Implemented 2026-10-21.

- TASK-0063 Channel logos in brand colours (Channels, My accounts, Human node select, Audit log, connection items), DEC-0042: **merged** (PR #83, REV-0057, QA-0057).
- TASK-0064 Eight built-in templates for real processes (refund, leave, social post, large order, expense claim, purchase request, support escalation, feedback digest), built-in names in en and vi: **merged** (PR #84, REV-0058, QA-0058).
- TASK-0073 Translate the "not connected" label on a Human node whose channel has no connection yet (owner report: the select showed `approvals.notConnected`): **merged** (PR #95, REV-0066, QA-0066).

## Approval deadlines and inbox

REQ-0041, Accepted 2026-10-21 (the owner chose deadlines with reminders and one inbox for approvals), Implemented 2026-10-21.

- TASK-0065 Approvals inbox: one list of the runs waiting on the user, as owner or listed approver, answered in place; approvers on studio-only nodes; DEC-0043: **merged** (PR #86, REV-0059, QA-0059).
- TASK-0066 Human node deadlines: reminders, then reject, approve or escalate once; due times in the inbox; deadlines on the six channel templates: **merged** (PR #87, REV-0060, QA-0060).

## Workflow tests

REQ-0042, Accepted 2026-10-21 (the owner chose real models by default with a mock option, CI runs later, and test cases only on built-in templates), Implemented 2026-10-22.

- TASK-0067 Test cases (input, Human answers, checks), Run all / run one on the current version, test runs that send no e-mail, channel message, notification or callback, mock model option, Tests panel, DEC-0044: **merged** (PR #89, REV-0061, QA-0061).
- TASK-0068 Comparison with the latest suite run on an earlier version (Regression, Fixed, New), Run against version, suite history, Save as test case from a run, stale checks: **merged** (PR #90, REV-0062, QA-0062).
- TASK-0069 Test cases on every built-in template, copied to workflows made from them; handbook "Workflow tests" page (en, vi): **merged** (PR #91, REV-0063, QA-0063).

## Export to Python

REQ-0043, Accepted 2026-10-22 (the owner chose a runnable file with the mock by default, English comments, and subgraphs as their own graphs), Implemented 2026-10-22.

- TASK-0070 Generator: one readable, runnable LangGraph `.py` per workflow version, API route, same-path check against the studio's mock run for every built-in template, DEC-0045. **merged** (PR #93, REV-0064, QA-0064).
- TASK-0071 Editor "Code" tab ("View as code"; other languages may follow): code beside the canvas, the selected node's function highlighted, Copy and Download. **merged** (PR #94, REV-0065, QA-0065).
- TASK-0072 Handbook "Export to Python" page (en, vi) with the canvas → code table and a screenshot. **merged** (PR #96, REV-0067, QA-0067).

## Chat triggers

REQ-0044, Accepted 2026-10-22 (CLAR-0002: only verified linked chat accounts with the run right, a command word, one reply field, one input field), Implemented 2026-10-22.

- TASK-0074 Chat trigger rows per workflow, management API (share right, unique command per connection and place), Slack scopes check, Telegram webhook for messages, DEC-0046. **merged** (PR #98, REV-0068, QA-0068).
- TASK-0075 Slack events and Telegram messages start `source="chat"` runs; thread replies (started, result, error, waiting), private refusals, dedupe, rate limit, audit. **merged** (PR #99, REV-0069, QA-0069).
- TASK-0076 Editor "Chat triggers" dialog, Channels page events URL and missing-scope warning, Chat badge and sender in run history. **merged** (PR #100, REV-0070, QA-0070).
- TASK-0077 Handbook "Chat triggers" page (en, vi) with Slack and Telegram setup and a screenshot. **merged** (PR #101, REV-0071, QA-0071).
- TASK-0083 Settling a run (chat reply, callback, test record) survives a cancelled handler: `settled()` uses `_write_in_thread`; fixes the flaky `test_waiting_then_finished_and_errors`. **merged** (PR #113, REV-0076, QA-0076).
- TASK-0086 Alignment guardrails: ui-conventions rule 11 (one size variant per row, no hand-set heights/paddings/leading, baseline alignment), `e2e/helpers/alignment.ts` + `alignment.spec.ts`, `npm run lint:ui` on CI; editor and list headers fixed. **merged** (PR #118, REQ-0049, DEC-0055, REV-0079, QA-0079).

## Vietnamese language quality

REQ-0045, Approved 2026-10-23 (owner approved the glossary and fix plan steps 1-8; archive tags and branch pruning skipped), Implemented 2026-10-23.

- TASK-0078 Glossary (ui-conventions rule 10), vi locale polish and natural-Vietnamese pass, locale parity/glossary test, README features, Vietnamese handbook wording. **merged** (PR #107).

## TypeScript in Code mode

REQ-0046, Accepted 2026-10-23 (feasibility study Option A: Deno; owner approved P0-P2, P3 out of scope), Implemented 2026-10-23.

- TASK-0079 Code-mode language registry (`engine/code_languages.py`), `data.language` (default Python), `STUDIO_CODE_LANGUAGES`, `CODE_LANGUAGE_UNSUPPORTED`, DEC-0048. **merged** (PR #109, REV-0072, QA-0072).
- TASK-0080 TypeScript on Deno: `code_runner.ts`, zero-permission `deno run`, V8 heap cap, npm allowlist (`STUDIO_CODE_TS_PACKAGES`), `docker/studio-code-ts`, compose and CI (Deno for pytest, a Docker job that builds both Code images), DEC-0049. **merged** (PR #110, REV-0073, QA-0073).
- TASK-0081 Editor: `CodeEditor` (CodeMirror Python/TypeScript) with a language picker, TypeScript starter, generated `State` type and `state.` completions, "TS" canvas badge, per-language admin card, en/vi, glossary, handbook (en, vi), vitest and e2e `code-typescript.spec.ts`, DEC-0050. **merged** (PR #111, REV-0074, QA-0074).

REQ-0047, Accepted 2026-10-23, Implemented 2026-10-23: the LangGraph.js export, deferred as P3 of REQ-0046, is now in scope (the other P3
items, type-check diagnostics and full IntelliSense, stay out).

- TASK-0082 TypeScript export: `export_common.GraphWriter` shared by both exporters, `typescript_export.to_typescript`, the `exporters` registry, `?language=` on the export API (`EXPORT_LANGUAGE_UNSUPPORTED`, `TYPESCRIPT_EXPORT_UNAVAILABLE`), Code tab language picker, en/vi, handbook (en, vi), snapshot + `deno check` tests, DEC-0051. **merged** (PR #112, REV-0075, QA-0075).

## Agent chat

REQ-0048, Accepted 2026-10-23 (owner decisions 1-6 on audience, access, memory, Human "answered by", step visibility,
attachments/embed later and retention; DEC-0052, DEC-0053, DEC-0054). Phase 1, the studio Chat tab, is done. Phase 2, the
public page `/c/{slug}`, is done as REQ-0074 (0.9.0).

- TASK-0084 Web chat backend: chat sessions and turns (migration 0035), the `web` chat trigger with its settings, one
  `source="chat"` run per message over the run socket with the history window, reply-once answers, `node_token.field`,
  Human `answered_by`, retention cleanup, `CHAT_*` errors. merged in #116 (REV-0077, QA-0077).
- TASK-0085 Studio Chat tab: shadcn Message Scroller / Message / Bubble / Trace / Code Block, a sanitised Markdown answer,
  chats list and New chat, Builder / Visitor view by the step setting, Human nodes answered in the chat or waiting for
  a reviewer, the Chat settings dialog, the Human "Answered by" option, handbook pages. merged in #117 (REV-0078, QA-0078).

## Comparison pages

REQ-0069, Done.

- TASK-0113 Handbook: Superstep vs visual builders and vs agent frameworks (en, vi). **merged** (PR #141, REV-0105, QA-0105).

## Workflows as MCP tools

REQ-0070, Done. DEC-0061.

- TASK-0114 Opted-in workflows as MCP tools at `/mcp` (Streamable HTTP), migration 0038. **merged** (PR #142, REV-0106, QA-0106).

## Runs across restarts

REQ-0071, Done. DEC-0062.

- TASK-0115 Start-up recovery for the in-memory queue, and restart tests. **merged** (PR #143, REV-0107, QA-0107).
- TASK-0127 An answer to a waiting run is kept on the run until the resumed segment records something, so a restart
  does not lose it (migration 0039). **merged** (PR #163, REV-0115, QA-0115).

## Agent node

REQ-0072, Accepted 2026-10-25, Done 2026-10-26 (CLAR-0003: all recommended options; inline tools, approval as for Human nodes,
approve or reject, a rejection is told to the model, a last call without tools at the round limit, answer plus
optional steps, optional history field, Python and LangGraph project exports first). DEC-0063 (accepted 2026-10-25): the node is
expanded into LangGraph model and tool steps, one tool call per step.

- TASK-0116 Engine: expansion, model calls with tools through the provider registry (Anthropic over plain HTTP),
  MCP / HTTP / built-in / knowledge base tools, round limit, mock, validator, errors. **merged** (PR #144, REV-0108, QA-0108).
- TASK-0117 Approval before a tool call through the Human approval path; restart tests. **merged** (PR #146, REV-0110, QA-0110).
- TASK-0118 Editor settings, trace grouping by round, chat steps, e2e. **merged** (PR #145, REV-0109, QA-0109).
- TASK-0119 "Tool called" test check, Support agent template with tests, Python and project export, TypeScript
  refusal. **merged** (PR #147, REV-0111, QA-0111).
- TASK-0120 Handbook (en, vi), comparison pages, CHANGELOG. **merged** (PR #148, REV-0112, QA-0112).
- TASK-0125 LangGraph.js export of Agent nodes (CLAR-0003 question 8, also REQ-0047); the TypeScript refusal is
  removed. **merged** (PR #158, REV-0113, QA-0113).

## Agent workflow tools

REQ-0073, Accepted 2026-10-26, Done 2026-10-27 (CLAR-0004: all recommended options; another workflow as an Agent tool, the supervisor
pattern for several agents; a linked child run; approvals inside the child passed up; the child's latest saved
version; a nested trace; Python, project and TypeScript exports). DEC-0066 (accepted 2026-10-26): a workflow tool is a
linked child run that the parent's tool step waits for.

- TASK-0133 Tool settings, parameters and results from the child's state fields, the snapshot at planning, cycle
  and depth checks across subgraphs and workflow tools, validator codes. **merged** (PR #177; REV-0117, QA-0117).
- TASK-0134 Linked child runs: migration, `AwaitChild`, `start_child`, resume of the parent when a child settles,
  cancel cascade, restart tests. **merged** (PR #178; REV-0118, QA-0118).
- TASK-0135 Approvals inside a child with both workflow names; parent and children in the API, run page and history.
  **merged** (PR #179; REV-0119, QA-0119).
- TASK-0136 Editor tool card, nested trace in the studio and the chat, e2e. **merged** (PR #180; REV-0120, QA-0120).
- TASK-0137 "Tool called" test check, "Support team" template, Python, project and TypeScript exports. **merged**
  (PR #181; REV-0121, QA-0121).
- TASK-0138 Handbook (en, vi), comparison pages, CHANGELOG. **merged** (PR #182; REV-0122, QA-0122).

## Public chat page

REQ-0074, **Done** (TASK-0140 to TASK-0145, PRs #186 to #191, merged 2026-10-27). The CLAR-0005 answers take every
recommended option, except that the embed has both an iframe snippet and a script widget. DEC-0067 holds the design.
This is phase 2 of REQ-0048: a published chat at `/c/{slug}`. It ships in 0.9.0 with REQ-0073 (TASK-0139, #184).

- TASK-0140 Publish settings, public REST API by slug, visitor identity, limits and errors. **merged** (PR #186;
  REV-0123, QA-0123).
- TASK-0141 Public socket: runs as the owner, a filtered stream, visitor answers, daily cap, and the visitors list.
  **merged** (PR #187; REV-0124, QA-0124).
- TASK-0142 The `/c/{slug}` page, the publish settings UI, the visitors list in the Chat tab, and e2e. **merged**
  (PR #188; REV-0125, QA-0125).
- TASK-0143 Frame protection for the studio, `?embed=1`, the iframe snippet and the `widget.js` bubble. **merged**
  (PR #189; REV-0126, QA-0126).
- TASK-0144 Handbook (en, vi), comparison pages and CHANGELOG. **merged** (PR #190; REV-0127, QA-0127).
- TASK-0145 The chat's logo, with the title's first letter and a picture when there is none. Owner request
  2026-10-27. **merged** (PR #191; REV-0128, QA-0128).

## The superstep CLI, phase 1

REQ-0079 phase 1, planned on 2026-10-27 (DEC-0068, CLAR-0010). Merged on 2026-10-30
(PR #203, #205, and #207 to #212). Phase 2 is planned in the next section (DEC-0071).

- TASK-0149 CLI package, help, JSON, en and vi, completion, and the version on `/api/health`. **merged**
  (PR #203; REV-0129, QA-0129).
- TASK-0150 `install`, `adopt`, `start`, `stop`, `restart` and `logs`. **merged**
  (PR #205; REV-0130, QA-0130).
- TASK-0151 `status`, `config` and `doctor`. **merged**
  (PR #207; REV-0137, QA-0136).
- TASK-0152 `backup`, `restore` and scheduled backups. **merged**
  (PR #208; REV-0138, QA-0138).
- TASK-0153 `upgrade` with a backup and automatic rollback. **merged**
  (PR #209; REV-0139, QA-0139).
- TASK-0154 `admin` and `uninstall`. **merged**
  (PR #210; REV-0140, QA-0140).
- TASK-0155 `deploy` to a Docker host over SSH. **merged**
  (PR #211; REV-0141, QA-0141).
- TASK-0156 `install.sh`, the package and image release, CI smoke, handbook and CHANGELOG. **merged**
  (PR #212; REV-0142, QA-0142).

## The superstep CLI, phase 2

REQ-0079 phase 2, planned on 2026-10-30 (DEC-0071, CLAR-0010). Medium-task workflow. Personal access
tokens, browser sign-in, pull and push, run, test in CI, and MCP over stdio. The owner confirmed this
set on 2026-10-30. TASK-0167 is merged (PR #214, merge `4d0ed17`). TASK-0168 is merged (PR #215, merge `575386c`). TASK-0169 is merged (PR #216, merge `b66ac50`). TASK-0170 is merged (PR #217, merge `1898f9f`). TASK-0171 is merged (PR #218, merge `f8b3aa1`).

- TASK-0167 Personal access tokens, browser sign-in, Settings, `login`, `logout` and `whoami`. **merged**
  (PR #214; REV-0143, QA-0143; merge `4d0ed17`).
- TASK-0168 `workflows list`, `export`, `import`, `pull` and `push`. **merged**
  (PR #215; REV-0144, QA-0144; merge `575386c`).
- TASK-0169 `run` and `runs list`, `show`, `cancel`. **merged**
  (PR #216; REV-0145, QA-0145; merge `b66ac50`).
- TASK-0170 `test` and JUnit XML. **merged**
  (PR #217; REV-0146, QA-0146; merge `1898f9f`).
- TASK-0171 `mcp` over stdio. **merged**
  (PR #218; REV-0147, QA-0147; merge `f8b3aa1`).
- TASK-0172 Handbook (en, vi) and CHANGELOG. **merged**
  (PR #219; REV-0148, QA-0148; merge `46e6bec`).

## Chat answer feedback

REQ-0075, planned on 2026-10-27 (DEC-0070, CLAR-0006). Thumbs up or down on a finished chat answer, on the public
page, the embed and the studio Chat tab. A thumbs down can carry a short comment. Builders see the mark, filter
visitor chats that have a thumbs down, and read 7-day and 30-day totals. A rated answer can become a test case.
When LangSmith tracing is on, the rating is sent as feedback on the run.

- TASK-0162 Rating storage, public and studio APIs, retention, errors. **merged** (PR #204; REV-0131, QA-0131).
- TASK-0163 Thumbs on the public page and the embed. **merged** (PR #204; REV-0132, QA-0132).
- TASK-0164 Chat tab: marks, filter, totals, save as test case, rating one's own chat. **merged** (PR #204; REV-0133, QA-0133).
- TASK-0165 LangSmith `user_rating` feedback, in the background. **merged** (PR #204; REV-0134, QA-0134).
- TASK-0166 Handbook (en, vi) and CHANGELOG. **merged** (PR #204; REV-0135, QA-0135).

## Parallel Agent tool calls

REQ-0076, planned on 2026-10-27 (DEC-0069, CLAR-0007). Medium-task workflow. A round's tool calls run together.
Each call keeps its own ledger entry. The owner confirmed this set on 2026-10-27. All five tasks are merged.

- TASK-0157 Engine: one wave of tool slots, the cap, result order, the node setting off, and one checkpoint per wave. **merged** (PR #206; REV-0136, QA-0137).
- TASK-0158 Approvals and child runs inside a wave: the other calls finish, and the parent resumes once. **merged** (PR #213). Review of PR #213. QA: CI on `b16c468`.
- TASK-0159 The per-node switch and overlapping trace bars. **merged** (PR #213). Review of PR #213. QA: CI on `b16c468`.
- TASK-0160 Python, LangGraph project and TypeScript exports run the calls concurrently. **merged** (PR #213). Review of PR #213. QA: CI on `b16c468`.
- TASK-0161 Handbook (en, vi), env var, CHANGELOG, and the Support team e2e. **merged** (PR #213). Review of PR #213. QA: CI on `b16c468`.

## Agent attachments and hand-offs (done)

Written on 2026-10-27 from what REQ-0073 and REQ-0074 left out ("write the REQs for the 3 possible directions first"). The
owner answered every CLAR with the recommended options the same day. REQ-0079 phase 1, REQ-0079 phase 2, REQ-0075, and REQ-0076 are completed above.
REQ-0077 and REQ-0078 were subsequently planned, merged into `develop`, and released in `0.10.0` (TASK-0190).

- REQ-0077 File attachments in the chat: documents, and images for vision models (CLAR-0008, TASK-0174 to TASK-0178). **done** (`0.10.0`).
- REQ-0078 Hand-off from one Agent node to another in the same workflow (CLAR-0009, TASK-0179 to TASK-0184). **done** (`0.10.0`).

## Owner requests

Asked for in chat, with no requirement of their own. Review and QA are in each task file unless an artifact is named.

- TASK-0121 Phone layout, and one fixed set of Config tabs for every node. **merged** (PR #150).
- TASK-0122 Intro video remade with the new features (en, vi). **merged** (PR #152).
- TASK-0123 Fixes: time travel after a Condition (REQ-0051), and restart recovery counting resumes (REQ-0071).
  **merged** (PR #153).
- TASK-0126 Vietnamese "Hàm" label, a "choose a knowledge base" hint, and the template's missing setup listed when
  it opens (REQ-0007, REQ-0015, REQ-0072). **merged** (PR #160, REV-0114, QA-0114).
- TASK-0129 Factory housekeeping: review and QA records for TASK-0125 to TASK-0128, requirement statuses, this
  roadmap, DEC-0064, verification commands in the tool policy. **merged** (PR #168).
- TASK-0130 Per-command `factory verify` timeout (framework 6e66d20); the backend suite gets 900 s. **merged** (PR #170).
- TASK-0131 Framework fixes (513545e): skills update unedited copies, `gc --no-tasks` / `--no-runs`, `deps` skips build
  output and records portable commands. **merged** (PR #172).
- TASK-0132 Workflow check messages in the UI language: codes in the API (`issues`), `validation.<CODE>` in
  both locales, DEC-0065 (REQ-0045). **merged** (PR #174; REV-0116, QA-0116).
- TASK-0146 Run trace layout: the summary bar's items no longer break mid-word, its divider stays short, and a
  workflow tool's steps sit under the tool call, ending at the duration column. **merged** (PR #193).
- TASK-0147 The canvas marks nodes from the open run's events, so the steps a parent run takes on the server after
  its workflow tool's child (End included) show as done (REQ-0073). **merged** (PR #198).
- TASK-0148 A task PR moves its own task to done when the owner approves the merge (framework 338d7a8); TASK-0139 to
  TASK-0144 link their review and QA. **merged** (PR #199).

## Public chat SDK and toolkit

REQ-0082 / PLAN-0002, accepted on 2026-10-31: phase 1 TASK-0215–0219 is merged (#273–277). The owner requested continuing the next task on 2026-11-02.

- TASK-0220 TypeScript headless chat SDK 0.2.0 — done, merged through #285 on 2026-11-02 after owner approval and all 20 checks passed; REV-0215 / QA-0215.
- TASK-0221 Python chat SDK — done, merged through #286 after rebase to develop and 19 passing checks; REV-0216 / QA-0216. Shared version remains 0.10.2 until a later approved release.
- TASK-0222 sample host/e2e — done, merged through #287 after rebase to develop and 21 passing checks; REV-0217 / QA-0217. Screenshots remain CI artifacts / temporary files, outside Git.
- TASK-0223 shared React extraction — done; owner approved merging #288 into develop on 2026-11-02, with final-head CI gating integration. REV-0218 / QA-0218; full Factory profile 8/8 and targeted/visual acceptance passed. npm workspace, common chat presentation/shadcn primitives, v1 public page and build/CI/Docker compatibility; four-variant visual regression and <=5 percent bundle-growth gate. React hooks/theme/widget/native features remain later PLAN-0002 tasks; no package release authorised.

- TASK-0224 public React toolkit — done; owner accepted #289 on 2026-11-03 for rebased single-commit Ready delivery. useChat/public components, scoped CSS, independent en/vi/theme, Vite example and React 18/19 browser coverage; REV-0219 / QA-0219. Reviewed head passed 21 checks plus one expected publish skip; final-head validation/CI gates Ready. Merge/publication remain unauthorised.

- TASK-0224–0226 web toolkit/widget/docs — merged through #289–291; #291 integrated at 02361fbd after 22 checks passed.
- 2026-11-03 owner amendment: temporarily defer native TASK-0227/0228. Prioritise TASK-0229 (edit message) then TASK-0230 (regenerate answer) for 0.11.0. The owner accepted DEC-0084; TASK-0229 merged through #292 at 42333ffc after all 22 final single-commit checks passed. TASK-0230 merged through #293 at d2119965 after all 22 final-head checks passed. TASK-0238 is done for owner-authorised 0.11.0 release, with REV-0224/QA-0224, passing local package/runtime/migration/handbook/full verification and 22 reviewed-head CI checks; final lifecycle-head CI gates merge. PLAN-0002 records revised release grouping and validation. Native scope remains incomplete; no new version/tag is published by this delivery.

- TASK-0254 chat layout and owner UI feedback batches — merged develop in PR #300 at 9e117dcc after 23 checks/two expected skips. Original chat layout head 16941171 passed 22 CI checks (REV-0227 / QA-0227). All four UI batches are collected; latest additions include Config General, channel expansion, Share labels, explicit managed-export TODO placeholders and an owner-approved separate workflow-menu Chat history & feedback dialog with attached Palette/Config tab headers. Public-chat error-state handling is improved, but its reported first-message failure still needs the affected URL/environment for diagnosis. Owner approved all UI previews and requested v0.11.1 preparation; full local verification, corrected browser regressions and installed-package checks pass. Candidate versions: shared app/Python 0.11.1, React 0.1.1, TypeScript SDK unchanged 0.2.0. Owner explicitly approved merge, then v0.11.1 tagging/publication; execution continues in TASK-0255. Screenshots stay outside Git.

## Generic events, connections and model policy

REQ-0083, owner requested implementation on 2026-11-01 after selecting generic integrations over vendor-specific canvas nodes. PLAN-0003 and DEC-0081 describe the delivery; DES-0001 covers existing-surface UX. No production cutover or release is authorised.

- TASK-0231 Model fallback policy — done, merged into develop through #278 on 2026-11-02 after 20 passing checks (REV-0208, QA-0208).
- TASK-0232 Event bindings, Telegram metadata and signed JSON sources — done, merged into develop through #279 on 2026-11-02 after 20 passing checks (REV-0209, QA-0209).
- TASK-0233 Managed tools/connections through existing MCP nodes and Agent slots — done, merged into develop through #280 on 2026-11-02 after 20 passing checks (REV-0210, QA-0210).
- TASK-0234 Expense example, end-to-end tests and bilingual guide — done; owner approved merge of #281 into develop on 2026-11-02; final-head CI gates merging.

## Additional managed adapters

REQ-0084, DES-0002, DEC-0082, PLAN-0004: owner requested generic HTTP API and services already in approval channels on 2026-11-02, then approved merging the delivery PRs into develop. Live sends/cutover remain outside this delivery.

- TASK-0235 Generic managed HTTP API — done, merged into develop through #282 on 2026-11-02 after 20 passing checks (REV-0212, QA-0212).
- TASK-0236 Slack/WhatsApp/Email/Teams actions using existing channels — done, merged into develop through #283 on 2026-11-02 after 20 passing checks (REV-0213, QA-0213).

REQ-0085, DES-0003, DEC-0083, PLAN-0005: owner additionally requested Google Drive on 2026-11-02.

- TASK-0237 Managed Google Drive — done, merged into develop through #284 on 2026-11-02 after 20 passing checks (REV-0214, QA-0214).

## Browser tools, recipes and proxies

REQ-0086, DES-0004, ARCH-0002, DEC-0085 and PLAN-0006: **Accepted 2026-11-06** (owner: "OK, go ahead and build it" after amendments). Studio first milestone landed: TASK-0241–0250 + TASK-0253 merged. TASK-0251 merged in PR #321. TASK-0252 merged in PR #323 (REV-0244, QA-0244). On 2026-11-07 the owner recorded two export drivers and asked for TASK-0261 and TASK-0262. TASK-0261 is merged in PR #329 (`10300e20`, REV-0256, QA-0256). TASK-0262 is merged in PR #334 (`ddafdd18`, REV-0254, QA-0254). The owner closed AC11 on 2026-11-07. REQ-0086 is **done** and released in `0.12.0`. Existing Agent tools, dynamic chat/workflow/search URLs, shared browser connections with required origin whitelist, proxy/profile policy, flexible-but-safe safety toggles, reusable recipes, local Playwright **and** Browserless sessions that persist across chat turns, nine tools including upload/download/evaluate JS, and studio UI/handbook. Implementation PRs #303–#316 reconciled with the Accepted package and merged into develop.

- TASK-0241 — browser contracts, whitelist, toggles and scoped connection metadata. **done** (merged #303).
- TASK-0242 — effective browser egress, whitelist and connection-level proxy policy. **done** (merged #304).
- TASK-0243 — isolated local Playwright runtime and nine bounded operations. **done** (merged #308).
- TASK-0244 — Browserless remote (self-hosted Superstep controller) and origin-scoped login profiles. **done** (merged #309).
- TASK-0245 — conversation/run-bound sessions (cross-turn), ordered Agent calls and lifecycle. **done** (merged #310).
- TASK-0246 — configurable mutating approvals, expired/lost sessions and uncertain-effect recovery. **done** (merged #311).
- TASK-0247 — dynamic URL bindings, whitelist checks, search/fetch and missing context. **done** (merged #312).
- TASK-0248 — typed reusable recipes through existing tool surfaces. **done** (merged #313).
- TASK-0249 — connection/whitelist/proxy/toggle/profile settings UI. **done** (merged #314).
- TASK-0250 — Agent/recipe config and filtered trace/chat UI. **done** (merged #315).
- TASK-0253 — studio integrated acceptance, example workflow and English handbook. **done** (merged #316).
- TASK-0251 — executable Python/plain and project exports. **done**, merged in PR #321 (REV-0255, QA-0255).
- TASK-0252 — executable TypeScript/plain and project exports. **done**, merged in PR #323 (REV-0244, QA-0244).
- TASK-0261 — live Playwright/Browserless page in the Python export. **done**, merged in PR #329 (`10300e20`, REV-0256, QA-0256).
- TASK-0262 — the same live page in the TypeScript export. **done**, merged in PR #334 (`ddafdd18`, REV-0254, QA-0254). AC11 closed.

See [PLAN-0006](.factory-state/artifacts/PLAN-0006-browser-tools.md) for dependencies, requirement traceability, deferred triggers and gates. Owner acceptance of the **amended** package and `factory ready` precede task-start. Existing unrelated SDK task state is unchanged.

## Documentation links and local tunnel

REQ-0087, DES-0005, DEC-0086 and PLAN-0007: **Accepted 2026-11-07** (DEC-0086 option A). Teams/e-mail links and tour deferred.

- TASK-0259 — handbook page "Expose a local studio" (Cloudflare Tunnel, ngrok, Dev Tunnels, `STUDIO_PUBLIC_URL`). **done** (#320).
- TASK-0260 — contextual handbook links in Settings → Channels. **done** (this PR).

## Code export gap fixes

REQ-0088, DEC-0087, PLAN-0008 (owner-authorised 2026-11-07).

- TASK-0263 — service stubs fail fast in live runs; missing targets fail. **done**.
- TASK-0264 — export model fallback. **done**.
- TASK-0265 — HTTP safeguards in exports. **done**.
- The former TASK-0266 proposal was removed from the backlog. Adapters moved to REQ-0089. On 2026-11-07 the owner declined cross-language code nodes and authorised the other three as REQ-0090.

## Code export parity and adapters

REQ-0089, DEC-0088, PLAN-0009 (owner-authorised 2026-11-07, "Do it").

- TASK-0267 — HTTP Tool connects to the checked address (DNS rebinding), SNI/certificate on the name. **done**.
- TASK-0268 — LLM fallback for messages with attachments. **done**.
- TASK-0269 — MCP export adapter. **done**.
- TASK-0270 — Retriever export adapter. **done**.
- TASK-0271 — Send email export adapter. **done**, merged in PR #333 (`bbbd23b2`).
- TASK-0272 — Factory metadata cleanup (TASK-0253 review, distinct REV/QA ids). **done** (REV-0258, QA-0258), merged in PR #335 (`5f68852f`).

## Export slots, approvals and managed connections

REQ-0090, DEC-0090, PLAN-0010 (owner-authorised 2026-11-07). The owner declined cross-language code nodes on 2026-11-07.

- TASK-0273 — per-node LLM credential slots. **done** (REV-0259, QA-0259) on PR #336.
- TASK-0274 — approval channel, deadline, reminders and AI review. **done** (REV-0260, QA-0260) on PR #336.
- TASK-0275 — managed connection calls from environment JSON. **done** (REV-0261, QA-0261) on PR #336.

These three share `factory/req-0090-export-remaining` because the exporters are one pair of files. REQ-0086, REQ-0089 (after TASK-0272 merged) and REQ-0090 are **done** and released in `0.12.0`.

## Releases

- TASK-0124 Version 0.7.0: comparison pages, workflows as MCP tools, runs across restarts, Agent node, phone layout,
  intro video. **released** (PR #155 to main, tag `v0.7.0`).
- TASK-0128 Version 0.8.0: the TypeScript export of Agent nodes, template setup hints, an answer kept across a
  restart. **released** (PR #166 to main, tag `v0.8.0`).
- TASK-0139 Version 0.9.0: workflows as Agent tools, the public chat page, workflow checks in the UI language.
  **released** (PR #196 to main, tag `v0.9.0`).
- TASK-0190 Version 0.10.0: chat attachments, agent hand-offs and the Help desk template, AI review of approvals,
  the `sstep` alias. **released** (PR #242 to main, tag `v0.10.0`).
- TASK-0202 Version 0.10.1: scheduled-backup S3 manifest, AI review usage, Playwright e2e in CI, S3 multipart
  uploads, README update. **released** (PR #256 to main, tag `v0.10.1`).
- TASK-0211 Version 0.10.2: attachment storage, AI review and CLI sign-in safety fixes, hand-off before the
  first agent, request body ceilings, Human node answers in the chat, e2e race fixes. **released** (PR #267 to main,
  tag `v0.10.2`).
- Earlier releases (0.3.0 to 0.6.0: TASK-0096, TASK-0098, TASK-0100, TASK-0105, TASK-0111) and the tasks between
  TASK-0087 and TASK-0112 are not listed in this roadmap. Their task files and CHANGELOG.md have the details.

## 0.11.0 Release

Owner explicitly instructed “Release it” after reviewing PR #294 and the release summary. Released through `main` (PR #295), tag `v0.11.0`, GitHub Release, PyPI (`0.11.0`), npm (`@superstep/sdk` `0.2.0`, `@superstep/react` `0.1.0`), and GHCR images (TASK-0238, TASK-0239, TASK-0240).

## 0.11.1 and 0.11.2 Releases

Post-release owner follow-ups: TASK-0254 (PR #300) and TASK-0256 (PR #305) were merged into `develop` and shipped as Superstep **0.11.1** (TASK-0255, tag `v0.11.1`, `@superstep/react` `0.1.1`) and **0.11.2** (TASK-0257, tag `v0.11.2`, `@superstep/react` `0.1.2`), with `@superstep/sdk` staying at `0.2.0`.

## 0.12.0 Release

TASK-0276 released integrated `develop` (`ca278c23`, PR #336) as Superstep **0.12.0** (`v0.12.0` and `sdk-react-v0.1.3`), shipping browser tools, code-export parity adapters/runtime, local studio tunnel docs, and migrations `0055`–`0058` across GitHub Release, PyPI, npm (`@superstep/react` `0.1.3`, `@superstep/sdk` unchanged at `0.2.0`), and GHCR. Cross-language code nodes stayed excluded by owner decision.

## Studio copyright and version

TASK-0277 shows the handbook copyright line (Superstep, Qui Nguyen, the year) and the running server version from `GET /api/health` on Studio sign-in and list pages. The editor canvas and public chat stay unchanged. **done** (REV-0263, QA-0263) on PR #339.

## React Native package

TASK-0227 (`@superstep/react-native` `0.1.0` and Expo example) and TASK-0228 (native WebView bridge guide) are **done**, completing REQ-0082 implementation (deferred follow-ups remain listed in PLAN-0002).

- TASK-0401 prepared `@superstep/react-native` `0.1.0` and published it to npm under `sdk-rn-v0.1.0` (REV-0390, QA-0390), expanding the `@superstep/sdk` peer range to `^0.2.0 || ^0.3.0 || ^0.4.0 || ^0.5.0` and bundling `LICENSE`; the owner explicitly waived manual iOS/Android simulator screenshots (`examples/react-native/MANUAL.md`) for `0.1.0`.

## Hygiene and handbook sync

REQ-0091, DEC-0090, PLAN-0011 (owner-authorised 2026-11-09).

- TASK-0279 — comment hygiene, Vite `import.meta.dirname`, Vietnamese handbook sync. **done**.

## Browser feature gate default-on

REQ-0092, DEC-0091, PLAN-0012 (owner-authorised 2026-11-09: enable discovery gate only).

- TASK-0280 — `STUDIO_ENABLE_BROWSER` defaults on (`unset`/`1`; `0` off); runtime gate stays opt-in; `dev.sh` English comments. **done**

## Factory hygiene sync, Observability, and Handbook links (`0.13.0`)

REQ-0093, REQ-0094, REQ-0095, REQ-0096 (`PLAN-0013`–`PLAN-0015`). **done**, released in **0.13.0** (`v0.13.0`).

- TASK-0281–TASK-0283: Sync vendored `.factory/` hygiene checks (`cd2e3f5`), clean repository hygiene debt, enforce checks in CI, and refresh README/handbook screenshots.
- TASK-0284–TASK-0293 (REQ-0094, PLAN-0013): `GET /api/ready` readiness check, OTel metrics & product health gauges, Settings → Usage admin dashboard, Compose observability profile (OTel Collector, Prometheus, Grafana, Jaeger), bilingual handbook updates, and `tzdata` support.
- TASK-0294–TASK-0308 (REQ-0095, PLAN-0014): Structured JSON logging (`STUDIO_LOG_FORMAT=json`), opt-in HTTP/SQL/Redis spans, Postgres & Redis exporter metrics, per-call LLM/embedding latency & cost tracking, usage budgets, SLO burn-rate alerts, and quality signals.
- TASK-0309 (REQ-0096, PLAN-0015) & TASK-0278: Teams & e-mail handbook links in Channels settings and public schedule API (`/api/hooks/workflows/{wid}/schedules`).

## Datasets (`0.13.0` – `0.14.0`)

REQ-0097, REQ-0098, REQ-0099, REQ-0100, REQ-0101, REQ-0102, REQ-0103 (`PLAN-0016`–`PLAN-0021`). **done**, released in **0.13.0** and **0.14.0**.

- TASK-0310–TASK-0323 (REQ-0097, REQ-0098, PLAN-0016): Native Dataset catalog, schema editor, grid UI, CSV import/export, workflow grants & scoped tokens, Dataset workflow node and read-only Agent tool, Python/TypeScript connected and standalone SQLite/PostgreSQL exports, and Studio form alignment.
- TASK-0324–TASK-0344 (REQ-0099, REQ-0100, PLAN-0017, PLAN-0018): Row delete capability, Agent insert/upsert, public chat/API Dataset access, write-only isolation, receipt redaction/expiry, null-safe case-insensitive filters, team ownership transfer, uniqueness, CSV fidelity, and Studio state UX.
- TASK-0345–TASK-0363 (REQ-0101, PLAN-0019): Nested AND/OR filters, server-side column summaries & grouping, aggregate node/Agent ops, frozen columns & virtual scrolling, long text/URL/timestamp/multi-select/auto-number columns, validation/display formats, atomic batch updates, clipboard range paste/fill, and **0.13.0** release (`TASK-0360`).
- TASK-0367–TASK-0373 (REQ-0103, PLAN-0021): Dataset Connected v1 OpenAPI contract, Python and TypeScript SDK clients (`@superstep/sdk` `0.4.0`), live Dataset grid invalidation/refresh, read-only public Dataset share links, and **0.14.0** release (`TASK-0373`, including Formula preview).
- TASK-0364–TASK-0366 & TASK-0374–TASK-0380 (REQ-0102, PLAN-0020): Dataset Formula execution parity in runtime and Python/TypeScript project exports, and Dataset Relation columns across Studio, Connected API, workflows, and exports (shipped in **0.15.0**).

## Code dependencies, Storage MVP, and Refactoring (`0.15.0`)

REQ-0104, REQ-0105 (`PLAN-0022`). **done**, released in **0.15.0** (`v0.15.0`).

- TASK-0381 (REQ-0104): Versioned Python and TypeScript dependency environments for Docker Code nodes (`STUDIO_ENABLE_CODE_ENVIRONMENTS=1`).
- TASK-0382–TASK-0385 (REQ-0105, PLAN-0022): Private Storage MVP collections and files (`fs`/`s3` backends), Studio Storage library browser, access grants, workflow text file reads, and acceptance docs/tests.
- TASK-0386–TASK-0394: Factory framework hygiene sync (`f367805`), unified `<StudioHeader>` & mobile UI polish, modular refactoring under the 600-line ceiling (`DatasetGrid`, `RunService`, `dataset_rows`, `telemetry`, `agents`, CLI `backup`, export engine), doc/installer sync, and **0.15.0** release (`TASK-0393`, `@superstep/sdk` `0.5.0`, `@superstep/react` `0.1.6`).

## Studio Authoring MCP, Workflow library, and Mobile polish (`0.16.0` – `0.16.1`)

- TASK-0395–TASK-0398 (**0.16.0**, `v0.16.0`): Dedicated mobile Dataset detail screen and default-on Storage (`STUDIO_ENABLE_STORAGE=1`, TASK-0395), workflow template library upgrade with 5 new templates, filters, badges, and sanitize fixes (TASK-0396), non-destructive Studio Authoring MCP (`/mcp/studio`) with PAT + OAuth 2.1 PKCE/DCR/consent UI (TASK-0397), and **0.16.0** release (TASK-0398).
- TASK-0399–TASK-0400 (**0.16.1**, `v0.16.1`): Mobile two-screen Storage UX, inline `FilterBar` selectors on mobile, Studio MCP code copy button placement, `Alert` icon alignment in `@superstep/react` (`0.1.7`), and **0.16.1** release (TASK-0400).

## Storage Phase 2 (`0.17.0`)

REQ-0106, `PLAN-0023`. **done**, released in **0.17.0** (`v0.17.0`, `@superstep/sdk` `0.6.0`, `@superstep/react` `0.1.8`).

- TASK-0402–TASK-0408: `storage` canvas node (`read_file`, `write_file`, `list_files`), Agent storage tools, and read/write grants (TASK-0402); public Storage share links (`/storage-view#<token>`, TASK-0403); Studio MCP Storage authoring tools (TASK-0404); scoped Storage API tokens (`sttok_`), Public v1 Storage endpoints, and Python/TypeScript `StorageClient`s (TASK-0405); one-click inline Dataset & Storage workflow grants in Workflow Editor (TASK-0406); Python & TypeScript code export for Storage nodes, attachments, and Agent tools (TASK-0407); and **0.17.0** release (TASK-0408).

## Performance & Slim packaging (`0.18.0`)

REQ-0107. **done**, released in **0.18.0** (`v0.18.0` on `main`, GHCR, PyPI).

- TASK-0409–TASK-0412: Split `[test]`/`[dev]` extras from production runtime dependencies and added multi-stage `superstep-lite` image without Deno (TASK-0409); non-blocking async workflow runtime (`arun_stream`), pooled HTTP clients, non-blocking `JobQueue.adequeue`, SQLite WAL/NORMAL pragmas, and tunable DB/thread pools (TASK-0410); SNI-keyed HTTP Tool connection pooling, cached default `SSLContext`, literal-IP SSRF fast path, `asyncio` default `ThreadPoolExecutor` sizing, and zero-hop `InMemoryRunBus.afinish` (TASK-0411); and **0.18.0** release (TASK-0412).

## Current Delivery Status

- As of **v0.18.0** (2026-12-16): all planned requirements (`REQ-0001`–`REQ-0107`), implementation plans (`PLAN-0001`–`PLAN-0023`), and delivery tasks (`TASK-0001`–`TASK-0412`) are completed and released. No active backlog items remain open.

