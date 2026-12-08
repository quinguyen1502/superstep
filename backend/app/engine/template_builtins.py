"""Additional built-in workflow templates, categories, and mock test cases.

Kept separate from `templates.py` to keep each file concise and well within the 600-line ceiling.
Every template here is pure data; persistence and permissions live in `TemplateService`.
"""
from __future__ import annotations

CATEGORIES = ("starter", "approvals", "agents", "data", "integrations")

CATEGORY_BY_ID: dict[str, str] = {
    "builtin-chatbot": "starter",
    "builtin-rag": "starter",
    "builtin-approval": "starter",
    "builtin-router": "starter",
    "builtin-refund-approval": "approvals",
    "builtin-leave-request": "approvals",
    "builtin-social-post": "approvals",
    "builtin-large-order": "approvals",
    "builtin-expense-claim": "approvals",
    "builtin-purchase-request": "approvals",
    "builtin-support-escalation": "agents",
    "builtin-support-agent": "agents",
    "builtin-support-team": "agents",
    "builtin-help-desk": "agents",
    "builtin-feedback-digest": "data",
    "builtin-ticket-intake": "data",
    "builtin-dataset-summary": "data",
    "builtin-storage-qa": "data",
    "builtin-code-transform": "integrations",
    "builtin-managed-expense-review": "integrations",
}


def _s(*fields: str) -> list[dict]:
    out = []
    for f in fields:
        name, _, kind = f.partition(":")
        out.append({"name": name, "type": (kind or "string").rstrip("+"), **({"reducer": "append"} if kind.endswith("+") else {})})
    return out


def _n(i: str, t: str, x: int, y: int, **data) -> dict:
    return {"id": i, "type": t, "position": {"x": x, "y": y}, "data": data}


def _e(i: str, s: str, t: str, label: str | None = None) -> dict:
    return {"id": i, "source": s, "target": t, **({"label": label} if label else {})}


def _case(name: str, inp: dict, answers: dict | None = None, *checks: dict) -> dict:
    return {"name": name, "input": inp, "answers": answers or {}, "checks": [{"kind": "status", "value": "ok"}, *checks]}


def _ran(node: str, ran: bool = True) -> dict:
    return {"kind": "node", "node": node, "ran": ran}


def _is(field: str, value) -> dict:
    return {"kind": "field", "field": field, "op": "equals", "value": value}


def _filled(field: str) -> dict:
    return {"kind": "field", "field": field, "op": "not_empty"}


EXTRA_BUILTINS: list[dict] = [
    {
        "id": "builtin-ticket-intake",
        "name": "Ticket intake to Dataset",
        "description": "Classify incoming requests, write a summary, and insert a row into a Dataset.",
        "workflow": {
            "state": _s("message", "priority", "summary", "ticket:object"),
            "nodes": [
                _n("start", "start", 40, 200, label="Start"),
                _n(
                    "classify",
                    "llm",
                    260,
                    200,
                    label="Classify priority",
                    model="gpt-4o-mini",
                    output_field="priority",
                    prompt="Classify this support message priority as high, normal, or low.\n{{state.message}}",
                ),
                _n(
                    "summarize",
                    "llm",
                    500,
                    200,
                    label="Summarise issue",
                    model="gpt-4o-mini",
                    output_field="summary",
                    prompt="Write a concise one-line ticket title for:\n{{state.message}}",
                ),
                _n(
                    "save_ticket",
                    "dataset",
                    740,
                    200,
                    label="Insert ticket row",
                    dataset_id="",
                    operation="insert_row",
                    fields=["title", "priority", "status"],
                    arguments={
                        "values": {
                            "title": "{{state.summary}}",
                            "priority": "{{state.priority}}",
                            "status": "open",
                        }
                    },
                    output_field="ticket",
                ),
                _n("end", "end", 980, 200, label="End"),
            ],
            "edges": [
                _e("e1", "start", "classify"),
                _e("e2", "classify", "summarize"),
                _e("e3", "summarize", "save_ticket"),
                _e("e4", "save_ticket", "end"),
            ],
        },
    },
    {
        "id": "builtin-dataset-summary",
        "name": "Dataset weekly summary",
        "description": "Aggregate numbers from a Dataset by category, draft a summary, and e-mail the team.",
        "workflow": {
            "state": _s("stats:object", "report", "sent:object"),
            "nodes": [
                _n("start", "start", 40, 200, label="Start"),
                _n(
                    "aggregate",
                    "dataset",
                    260,
                    200,
                    label="Aggregate metrics",
                    dataset_id="",
                    operation="aggregate_rows",
                    fields=["amount", "category"],
                    arguments={"summaries": {"amount": "sum"}, "group_by": "category"},
                    output_field="stats",
                ),
                _n(
                    "write_report",
                    "llm",
                    500,
                    200,
                    label="Draft weekly report",
                    model="gpt-4o-mini",
                    output_field="report",
                    prompt="Write a brief weekly summary from these Dataset totals:\n{{state.stats}}",
                ),
                _n(
                    "notify",
                    "email",
                    740,
                    200,
                    label="E-mail the team",
                    to="team@example.com",
                    subject="Weekly dataset summary",
                    body="{{state.report}}",
                    format="text",
                    output_field="sent",
                ),
                _n("end", "end", 980, 200, label="End"),
            ],
            "edges": [
                _e("e1", "start", "aggregate"),
                _e("e2", "aggregate", "write_report"),
                _e("e3", "write_report", "notify"),
                _e("e4", "notify", "end"),
            ],
        },
    },
    {
        "id": "builtin-storage-qa",
        "name": "Document Q&A from Storage",
        "description": "Attach a text or CSV file from your Storage library to answer a question.",
        "workflow": {
            "state": _s("question", "answer"),
            "nodes": [
                _n("start", "start", 40, 200, label="Start"),
                _n(
                    "answer_doc",
                    "llm",
                    300,
                    200,
                    label="Answer from file",
                    model="gpt-4o-mini",
                    storage_file={"source": "file", "collection_id": "", "file_id": ""},
                    output_field="answer",
                    prompt="Answer using only the attached Storage file.\nQuestion: {{state.question}}",
                ),
                _n("end", "end", 560, 200, label="End"),
            ],
            "edges": [
                _e("e1", "start", "answer_doc"),
                _e("e2", "answer_doc", "end"),
            ],
        },
    },
    {
        "id": "builtin-code-transform",
        "name": "Data cleaner with Code",
        "description": "Normalise multi-line text in a Python Code node, then summarise the structured result.",
        "workflow": {
            "state": _s("raw_text", "cleaned:object", "summary"),
            "nodes": [
                _n("start", "start", 40, 200, label="Start"),
                _n(
                    "clean",
                    "tool",
                    280,
                    200,
                    label="Normalise lines",
                    mode="code",
                    language="python",
                    code='def main(state):\n    raw = str(state.get("raw_text") or "")\n    items = [line.strip() for line in raw.splitlines() if line.strip()]\n    return {"items": items, "count": len(items)}\n',
                    output_field="cleaned",
                ),
                _n(
                    "summarize",
                    "llm",
                    540,
                    200,
                    label="Summarise items",
                    model="gpt-4o-mini",
                    output_field="summary",
                    prompt="Summarise {{state.cleaned.count}} cleaned items:\n{{state.cleaned.items}}",
                ),
                _n("end", "end", 800, 200, label="End"),
            ],
            "edges": [
                _e("e1", "start", "clean"),
                _e("e2", "clean", "summarize"),
                _e("e3", "summarize", "end"),
            ],
        },
    },
    {
        "id": "builtin-managed-expense-review",
        "name": "Expense review & sheet log",
        "description": "Review an expense with AI suggestions, ask Slack approval, and log approved claims via Managed MCP.",
        "workflow": {
            "state": _s("claim", "amount:number", "check", "decision", "logged:object"),
            "nodes": [
                _n("start", "start", 40, 200, label="Start"),
                _n(
                    "review_policy",
                    "llm",
                    260,
                    200,
                    label="Check policy",
                    model="gpt-4o-mini",
                    output_field="check",
                    prompt="Check this expense claim against the $500 guideline.\n{{state.claim}} ({{state.amount}})",
                ),
                _n(
                    "approve",
                    "human",
                    500,
                    200,
                    label="Approve expense",
                    prompt="Approve logging this expense ({{state.amount}})?\n{{state.claim}}\n\n{{state.check}}",
                    output_field="decision",
                    approval={
                        "channel": "slack",
                        "auto": {
                            "mode": "suggest",
                            "rules": [{"field": "state.amount", "op": "gt", "value": 500, "effect": "human"}],
                            "judge": {
                                "credential_id": "",
                                "model": "gpt-4o-mini",
                                "instructions": "Review the claim against travel policy and suggest approve or reject.",
                            },
                            "min_confidence": 0.85,
                            "max_per_day": 50,
                            "notify": True,
                        },
                    },
                    deadline={"after": "2d", "remind_every": "1d", "on_timeout": "reject"},
                ),
                _n("route", "condition", 740, 200, label="Approved?", field="decision", default="rejected"),
                _n(
                    "log_entry",
                    "mcp",
                    980,
                    100,
                    label="Append to sheet",
                    server_id="",
                    tool="append_row",
                    arguments={"values": ["{{state.claim}}", "{{state.amount}}", "{{state.decision}}"]},
                    output_field="logged",
                ),
                _n("end", "end", 1220, 200, label="End"),
            ],
            "edges": [
                _e("e1", "start", "review_policy"),
                _e("e2", "review_policy", "approve"),
                _e("e3", "approve", "route"),
                _e("e4", "route", "log_entry", "approved"),
                _e("e5", "route", "end", "rejected"),
                _e("e6", "log_entry", "end"),
            ],
        },
    },
]


EXTRA_TESTS: dict[str, list[dict]] = {
    "builtin-ticket-intake": [
        _case(
            "Logs a normal support ticket",
            {"message": "Please resend invoice #4021"},
            None,
            _ran("save_ticket"),
            _filled("priority"),
            _filled("summary"),
            _filled("ticket"),
        ),
        _case(
            "Logs an urgent outage ticket",
            {"message": "Urgent: checkout returns HTTP 500 for all customers"},
            None,
            _ran("save_ticket"),
            _filled("ticket"),
        ),
    ],
    "builtin-dataset-summary": [
        _case(
            "Aggregates metrics and sends report",
            {},
            None,
            _ran("aggregate"),
            _ran("notify"),
            _filled("report"),
            _filled("sent"),
        ),
    ],
    "builtin-storage-qa": [
        _case(
            "Answers from attached Storage file",
            {"question": "What is the support escalation SLA?"},
            None,
            _ran("answer_doc"),
            _filled("answer"),
        ),
    ],
    "builtin-code-transform": [
        _case(
            "Normalises multiple lines",
            {"raw_text": "  Alpha  \n\n  Beta \n Gamma "},
            None,
            _ran("clean"),
            _is("cleaned", '{"count": 3, "items": ["Alpha", "Beta", "Gamma"]}'),
            _filled("summary"),
        ),
        _case(
            "Handles a single line",
            {"raw_text": " Single item "},
            None,
            _ran("clean"),
            _is("cleaned", '{"count": 1, "items": ["Single item"]}'),
            _filled("summary"),
        ),
    ],
    "builtin-managed-expense-review": [
        _case(
            "Approved expense logs to sheet",
            {"claim": "Flight to Hanoi", "amount": 240},
            {"approve": ["approved"]},
            _is("decision", "approved"),
            _ran("log_entry"),
            _filled("logged"),
        ),
        _case(
            "Rejected expense skips sheet log",
            {"claim": "Unapproved luxury suite", "amount": 950},
            {"approve": ["rejected"]},
            _is("decision", "rejected"),
            _ran("log_entry", False),
        ),
    ],
}
