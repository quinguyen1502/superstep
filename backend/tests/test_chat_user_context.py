"""Signed-in chat user context (`state.chat`) across Studio Chat and Public Chat."""
from __future__ import annotations

import json
import uuid

import pytest

from app.api.deps import run_service
from tests.test_chat_edits import edit_body, execute, prepare, revision_body
from tests.test_chat_sessions import ECHO, H, c, chat, say, user, wait_turns
from tests.test_public_chat_runs import say as pub_say, start as pub_start, turns as pub_turns


def _wf(chat_type: str | None = "object"):
    state = [
        {"name": "message", "type": "string"},
        {"name": "messages", "type": "list"},
        {"name": "reply", "type": "string"},
    ]
    if chat_type is not None:
        state.append({"name": "chat", "type": chat_type})
    return {
        "name": "Chat Identity Flow",
        "state": state,
        "nodes": [
            {"id": "s", "type": "start", "position": {"x": 0, "y": 0}, "data": {"label": "Start"}},
            {
                "id": "bot",
                "type": "llm",
                "position": {"x": 200, "y": 0},
                "data": {
                    "label": "Bot",
                    "prompt": "User {{state.chat.user.name}} ({{state.chat.user.email}}) says {{state.message}}",
                    "output_field": "reply",
                },
            },
            {"id": "e", "type": "end", "position": {"x": 400, "y": 0}, "data": {"label": "End"}},
        ],
        "edges": [
            {"id": "e1", "source": "s", "target": "bot"},
            {"id": "e2", "source": "bot", "target": "e"},
        ],
    }


def _registered():
    email = f"ctx-{uuid.uuid4().hex[:8]}@example.com"
    tok = c.post("/api/auth/register", json={"email": email, "password": "secret12"}).json()["data"]["token"]
    me = c.get("/api/me", headers=H(tok)).json()["data"]
    return tok, me["id"], email


@pytest.fixture(autouse=True)
def no_limits(monkeypatch):
    for k in ("READ", "VISITOR", "IP", "USER"):
        monkeypatch.setenv(f"STUDIO_PUBLIC_CHAT_RATE_{k}", "0")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def test_studio_chat_and_revisions_inject_chat_user_context():
    tok, uid, email = _registered()
    _, sid = chat(tok, wf=_wf("object"))
    assert say(tok, {"chat_session_id": sid, "message": "hello"})[-1]["status"] == "ok"
    view = wait_turns(tok, sid, 2)
    run_id = view["turns"][-1]["run_id"]
    run_input = json.loads(run_service().runs.get(run_id).input)
    expected_chat = {"user": {"id": uid, "name": email, "email": email, "kind": "studio"}, "meta": {}}
    assert run_input["chat"] == expected_chat
    assert f"User {email} ({email})" in view["turns"][-1]["text"]

    # Edit branch retains signed-in user context.
    edited = prepare(tok, sid, edit_body(view, 0, "edited hello")).json()["data"]
    assert execute(tok, edited)[-1]["status"] == "ok"
    edit_view = wait_turns(tok, edited["session"]["id"], 2)
    edit_input = json.loads(run_service().runs.get(edit_view["turns"][-1]["run_id"]).input)
    assert edit_input["chat"] == expected_chat

    # Regenerate branch retains signed-in user context.
    regen = prepare(tok, sid, revision_body(view, "regenerate")).json()["data"]
    assert execute(tok, regen)[-1]["status"] == "ok"
    regen_view = wait_turns(tok, regen["session"]["id"], 2)
    regen_input = json.loads(run_service().runs.get(regen_view["turns"][-1]["run_id"]).input)
    assert regen_input["chat"] == expected_chat


def test_public_signed_in_chat_injects_visitor_identity_not_owner():
    owner_tok, _owner_id, _owner_email = _registered()
    guest_tok, guest_id, guest_email = _registered()
    wid = c.post("/api/workflows", json=_wf("object"), headers=H(owner_tok)).json()["data"]["id"]
    slug = f"signed-{uuid.uuid4().hex[:8]}"
    assert c.put(f"/api/workflows/{wid}/chat", json={"enabled": True, "access": "signed_in", "slug": slug}, headers=H(owner_tok)).json()["success"]

    sid = c.post(f"/api/public/chat/{slug}/sessions", headers=H(guest_tok)).json()["data"]["id"]
    with c.websocket_connect(f"/ws/public/chat/{slug}?token={guest_tok}") as ws:
        ws.send_json({"chat_session_id": sid, "message": "log my claim"})
        evs = []
        while True:
            ev = ws.receive_json()
            evs.append(ev)
            if ev["type"] == "run_summary" or (ev["type"] == "error" and not ev.get("node")):
                break
    assert evs[-1]["status"] == "ok"
    view = c.get(f"/api/public/chat/{slug}/sessions/{sid}", headers=H(guest_tok)).json()["data"]
    rid = view["turns"][-1]["run_id"]
    run_input = json.loads(run_service().runs.get(rid).input)
    expected_chat = {"user": {"id": guest_id, "name": guest_email, "email": guest_email, "kind": "studio"}, "meta": {}}
    assert run_input["chat"] == expected_chat

    # Edit on signed_in public chat keeps the visitor identity.
    edited = c.post(
        f"/api/public/chat/{slug}/sessions/{sid}/edits",
        headers=H(guest_tok),
        json=edit_body(view, 0, "edited claim"),
    ).json()["data"]
    with c.websocket_connect(f"/ws/public/chat/{slug}?token={guest_tok}") as ws:
        ws.send_json({
            "chat_session_id": edited["session"]["id"],
            "message": edited["message"],
            "attachment_ids": edited["attachment_ids"],
            "edit_operation_id": edited["operation_id"],
        })
        while True:
            ev = ws.receive_json()
            if ev["type"] == "run_summary":
                assert ev["status"] == "ok"
                break
    edit_view = c.get(f"/api/public/chat/{slug}/sessions/{edited['session']['id']}", headers=H(guest_tok)).json()["data"]
    edit_input = json.loads(run_service().runs.get(edit_view["turns"][-1]["run_id"]).input)
    assert edit_input["chat"] == expected_chat


def test_anonymous_chat_and_non_object_chat_fields_never_inject_user():
    owner_tok = user()
    wid = c.post("/api/workflows", json=_wf("object"), headers=H(owner_tok)).json()["data"]["id"]
    slug = f"anon-{uuid.uuid4().hex[:8]}"
    assert c.put(f"/api/workflows/{wid}/chat", json={"enabled": True, "access": "anonymous", "slug": slug}, headers=H(owner_tok)).json()["success"]

    v, vt, sid = pub_start(slug)
    assert pub_say(v, slug, vt, {"chat_session_id": sid, "message": "hi"})[-1]["status"] == "ok"
    anon_view = pub_turns(v, slug, vt, sid, 2)
    anon_input = json.loads(run_service().runs.get(anon_view["turns"][-1]["run_id"]).input)
    assert "chat" not in anon_input

    # Workflows without `chat: object` (none or string) must not inject or overwrite `chat`.
    _, sid_none = chat(owner_tok, wf=ECHO)
    assert say(owner_tok, {"chat_session_id": sid_none, "message": "no field"})[-1]["status"] == "ok"
    view_none = wait_turns(owner_tok, sid_none, 2)
    assert "chat" not in json.loads(run_service().runs.get(view_none["turns"][-1]["run_id"]).input)

    _, sid_str = chat(owner_tok, wf=_wf("string"))
    assert say(owner_tok, {"chat_session_id": sid_str, "message": "string field"})[-1]["status"] == "ok"
    view_str = wait_turns(owner_tok, sid_str, 2)
    assert "chat" not in json.loads(run_service().runs.get(view_str["turns"][-1]["run_id"]).input)
