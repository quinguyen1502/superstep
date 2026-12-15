"""Workflow Storage read contract, authorization, redaction, and queue execution tests."""
import asyncio
import json
from time import time
from types import SimpleNamespace
from urllib.parse import quote
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select

from app.api import deps
from app.engine import providers
from app.engine.validator import validate
from app.models import Run, StorageFile, User
from app.models.database import MIGRATIONS_DIR
from app.repositories.teams import TeamRepository
from app.services.job_queue import InMemoryJobQueue
from app.services.run_worker import RunWorker
from test_datasets import auth, client, error  # noqa: F401
from test_identity_migration import db  # noqa: F401

BASE = "/api/storage/collections"


@pytest.fixture
def storage(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(tmp_path / "library"))
    monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "fs")
    monkeypatch.delenv("STUDIO_STORAGE_S3_BUCKET", raising=False)


def _create_collection(client, name="Docs", team_id=None, user="owner") -> str:
    res = client.post(BASE, headers=auth(user), json={"name": name, "team_id": team_id})
    assert res.status_code == 201, res.text
    return res.json()["data"]["id"]


def _upload(client, cid: str, data: bytes, *, name: str, mime: str, user="owner") -> dict:
    res = client.post(
        f"{BASE}/{cid}/files",
        content=data,
        headers={**auth(user), "X-File-Name": quote(name), "Content-Type": mime},
    )
    assert res.status_code == 201, res.text
    return res.json()["data"]


def _workflow_payload(name: str, *, collection_id: str, source: str = "file", file_id: str = "",
                      field: str = "", extra_state=None, prompt: str = "{{state.message}}"):
    storage_file = {"collection_id": collection_id, "source": source}
    if source == "file":
        storage_file["file_id"] = file_id
    else:
        storage_file["field"] = field
    state = [{"name": "message", "type": "string"}, {"name": "reply", "type": "string"}]
    if extra_state:
        state.extend(extra_state)
    return {
        "name": name,
        "state": state,
        "nodes": [
            {"id": "s", "type": "start", "position": {"x": 0, "y": 0}, "data": {"label": "Start"}},
            {
                "id": "m",
                "type": "llm",
                "position": {"x": 200, "y": 0},
                "data": {
                    "label": "Reader",
                    "model": "gpt-4o-mini",
                    "prompt": prompt,
                    "output_field": "reply",
                    "storage_file": storage_file,
                },
            },
            {"id": "e", "type": "end", "position": {"x": 400, "y": 0}, "data": {"label": "End"}},
        ],
        "edges": [
            {"id": "e1", "source": "s", "target": "m"},
            {"id": "e2", "source": "m", "target": "e"},
        ],
    }


def _save_workflow(client, payload: dict, user="owner") -> str:
    res = client.post("/api/workflows", headers=auth(user), json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]["id"]


def _ws_run(client, *, workflow_id: str | None = None, workflow: dict | None = None,
            inputs: dict | None = None, user: str = "owner") -> list[dict]:
    token = auth(user)["Authorization"].split(" ", 1)[1]
    events = []
    with client.websocket_connect(f"/ws/run?token={token}") as ws:
        req = {"input": inputs or {}}
        if workflow_id is not None:
            req["workflow_id"] = workflow_id
        if workflow is not None:
            req["workflow"] = workflow
        ws.send_json(req)
        while True:
            ev = ws.receive_json()
            events.append(ev)
            if ev["type"] in ("run_finished", "error", "run_cancelled", "run_waiting"):
                break
    return events


def _fake_provider(captured: list[str]):
    def invoke(prompt, model, cred, on_token, images=None):
        captured.append(prompt)
        marker_present = "SECRET-ALPHA-91" in prompt
        lines = [line for line in prompt.splitlines() if "," in line]
        return f"read_ok:marker={marker_present}:csv_lines={len(lines)}", {
            "provider": "openai",
            "model": model,
            "input_tokens": 10,
            "output_tokens": 5,
            "total_tokens": 15,
            "estimated": True,
        }

    return invoke


def test_two_workflows_reuse_file_with_input_ref_and_redacted_trace(client, storage, db, monkeypatch):
    captured: list[str] = []
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(providers.get("openai"), "invoke", _fake_provider(captured))

    cid = _create_collection(client, name="Reports")
    other_cid = _create_collection(client, name="Other")
    secret_txt = "SECRET-ALPHA-91\nLine two"
    txt = _upload(client, cid, secret_txt.encode("utf-8"), name="notes.txt", mime="text/plain")
    csv = _upload(client, cid, b"item,qty\nWidget,7\n", name="orders.csv", mime="text/csv")
    other_txt = _upload(client, other_cid, b"Wrong collection", name="other.txt", mime="text/plain")

    detail = client.get(f"{BASE}/{cid}/files/{txt['id']}", headers=auth("owner"))
    assert detail.status_code == 200 and detail.json()["data"]["name"] == "notes.txt"

    wf1 = _save_workflow(client, _workflow_payload("WF Static", collection_id=cid, source="file", file_id=txt["id"]))
    wf2 = _save_workflow(
        client,
        _workflow_payload(
            "WF Dynamic",
            collection_id=cid,
            source="input",
            field="doc_id",
            extra_state=[{"name": "doc_id", "type": "string"}],
        ),
    )

    # Missing grant fails explicitly before reading.
    evs = _ws_run(client, workflow_id=wf1, inputs={"message": "check"})
    assert evs[-1]["type"] == "error" and evs[-1]["error"]["code"] == "STORAGE_GRANT_DENIED"

    assert client.put(f"{BASE}/{cid}/access/grants/{wf1}", headers=auth("owner")).status_code == 200
    assert client.put(f"{BASE}/{cid}/access/grants/{wf2}", headers=auth("owner")).status_code == 200

    evs1 = _ws_run(client, workflow_id=wf1, inputs={"message": "read txt"})
    assert evs1[-1]["type"] == "run_finished", json.dumps(evs1[-1])
    assert evs1[-1]["state"]["reply"] == "read_ok:marker=True:csv_lines=0"

    evs2 = _ws_run(client, workflow_id=wf2, inputs={"message": "read txt dynamically", "doc_id": txt["id"]})
    assert evs2[-1]["type"] == "run_finished", evs2[-1]
    assert evs2[-1]["state"]["reply"] == "read_ok:marker=True:csv_lines=0"

    evs3 = _ws_run(client, workflow_id=wf2, inputs={"message": "read csv dynamically", "doc_id": csv["id"]})
    assert evs3[-1]["type"] == "run_finished", evs3[-1]
    assert evs3[-1]["state"]["reply"] == "read_ok:marker=False:csv_lines=2"

    # Cross-collection file ID is rejected without revealing metadata.
    cross = _ws_run(client, workflow_id=wf2, inputs={"message": "bad", "doc_id": other_txt["id"]})
    assert cross[-1]["type"] == "error" and cross[-1]["error"]["code"] == "STORAGE_FILE_NOT_FOUND"

    # Missing or blank input field fails explicitly.
    missing = _ws_run(client, workflow_id=wf2, inputs={"message": "bad", "doc_id": "  "})
    assert missing[-1]["type"] == "error" and missing[-1]["error"]["code"] == "STORAGE_FILE_INPUT_MISSING"

    # File contents must never enter persisted state, trace events, or checkpoints.
    assert any("SECRET-ALPHA-91" in prompt for prompt in captured)
    with db.session() as session:
        runs = list(session.scalars(select(Run)))
        assert len(runs) >= 3
        for run in runs:
            assert "SECRET-ALPHA-91" not in (run.events or "")
            assert "SECRET-ALPHA-91" not in (run.final_state or "")
            assert "SECRET-ALPHA-91" not in (run.checkpoint or "")
            assert "Widget,7" not in (run.events or "")
            assert "Widget,7" not in (run.final_state or "")


def test_team_scope_revocation_queue_and_triggers(client, storage, db, monkeypatch):
    captured: list[str] = []
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(providers.get("openai"), "invoke", _fake_provider(captured))

    personal_cid = _create_collection(client, name="Personal")
    team_cid = _create_collection(client, name="Team Docs", team_id="support")
    txt = _upload(client, team_cid, b"SECRET-ALPHA-91 team", name="team.txt", mime="text/plain")
    personal_txt = _upload(client, personal_cid, b"SECRET-ALPHA-91 personal", name="mine.txt", mime="text/plain")

    # Authoring check blocks referencing someone else's collection/file.
    error(
        client.post("/api/workflows", headers=auth("other"),
                    json=_workflow_payload("Steal", collection_id=personal_cid, file_id=personal_txt["id"])),
        404,
        "STORAGE_COLLECTION_NOT_FOUND",
    )

    wf = _save_workflow(client, _workflow_payload("Team WF", collection_id=team_cid, file_id=txt["id"]))
    other_cid = _create_collection(client, name="Other Personal", user="other")
    other_txt = _upload(client, other_cid, b"other", name="other.txt", mime="text/plain", user="other")
    other_wf = _save_workflow(client, _workflow_payload("Other WF", collection_id=other_cid, file_id=other_txt["id"]), user="other")
    # Admin/other personal scope mismatch.
    with db.session() as session:
        session.add(User(id="admin", email="admin@example.com", role="admin"))
        session.commit()
    admin_cid = _create_collection(client, name="Admin Personal", user="admin")
    error(client.put(f"{BASE}/{admin_cid}/access/grants/{other_wf}", headers=auth("admin")),
          409, "STORAGE_GRANT_SCOPE_MISMATCH")

    # Team collection requires workflow to be shared with the team first.
    error(client.put(f"{BASE}/{team_cid}/access/grants/{wf}", headers=auth("owner")), 409, "STORAGE_WORKFLOW_NOT_SHARED")
    assert client.put(f"/api/workflows/{wf}/team-shares", headers=auth("owner"),
                      json={"team_id": "support", "role": "viewer"}).status_code == 200
    assert client.put(f"{BASE}/{team_cid}/access/grants/{wf}", headers=auth("owner")).status_code == 200

    access = client.get(f"{BASE}/{team_cid}/access", headers=auth("owner")).json()["data"]
    assert [g["workflow_id"] for g in access["grants"]] == [wf]
    assert [w["id"] for w in access["workflows"]] == [wf]

    # Team member can run the granted team workflow.
    member_evs = _ws_run(client, workflow_id=wf, inputs={"message": "hi"}, user="member")
    assert member_evs[-1]["type"] == "run_finished"
    assert member_evs[-1]["state"]["reply"] == "read_ok:marker=True:csv_lines=0"

    # Queue worker re-checks grant and actor at execution time.
    jobs = InMemoryJobQueue()
    rid_ok = uuid4().hex[:12]
    rid_grant_revoked = uuid4().hex[:12]
    rid_member_removed = uuid4().hex[:12]
    with db.session() as session:
        session.add_all([
            Run(id=rid_ok, workflow_id=wf, input=json.dumps({"message": "queued"}), events="[]",
                status="queued", started=time(), owner="member", source="test"),
            Run(id=rid_grant_revoked, workflow_id=wf, input=json.dumps({"message": "queued"}), events="[]",
                status="queued", started=time(), owner="owner", source="test"),
            Run(id=rid_member_removed, workflow_id=wf, input=json.dumps({"message": "queued"}), events="[]",
                status="queued", started=time(), owner="member", source="test"),
        ])
        session.commit()
    worker = RunWorker(jobs, deps.run_service)
    assert asyncio.run(worker.run_job({"run_id": rid_ok, "workflow_id": wf, "owner": "member",
                                       "input": {"message": "queued"}, "source": "test"})) == "ok"

    # Revoking team membership before worker execution prevents queued run from succeeding.
    TeamRepository(db).remove_member("support", "member")
    captured_before = len(captured)
    assert asyncio.run(worker.run_job({"run_id": rid_member_removed, "workflow_id": wf, "owner": "member",
                                       "input": {"message": "queued"}, "source": "test"})) == "error"
    assert len(captured) == captured_before

    # Revoking workflow grant before worker execution fails inside the Storage read port.
    assert client.delete(f"{BASE}/{team_cid}/access/grants/{wf}", headers=auth("owner")).status_code == 200
    assert asyncio.run(worker.run_job({"run_id": rid_grant_revoked, "workflow_id": wf, "owner": "owner",
                                       "input": {"message": "queued"}, "source": "test"})) == "error"
    with db.session() as session:
        denied_run = session.get(Run, rid_grant_revoked)
        assert denied_run.status == "error"
        assert json.loads(denied_run.events)[-1]["error"]["code"] == "STORAGE_GRANT_DENIED"

    # Revoked workflow grant blocks owner WS runs too.
    revoked_evs = _ws_run(client, workflow_id=wf, inputs={"message": "after revoke"})
    assert revoked_evs[-1]["type"] == "error" and revoked_evs[-1]["error"]["code"] == "STORAGE_GRANT_DENIED"

    # Re-grant and verify public/API triggers, ad-hoc unsaved runs, and exports are denied.
    assert client.put(f"{BASE}/{team_cid}/access/grants/{wf}", headers=auth("owner")).status_code == 200
    tok = client.post(f"/api/workflows/{wf}/tokens", headers=auth("owner"), json={"name": "hook"}).json()["data"]["token"]
    hook_res = client.post(f"/api/hooks/workflows/{wf}/runs", headers={"Authorization": f"Bearer {tok}"}, json={"input": {"message": "api"}})
    assert hook_res.status_code in (200, 202), hook_res.text
    hook_rid = hook_res.json()["data"]["run_id"]
    assert asyncio.run(worker.run_job({"run_id": hook_rid, "workflow_id": wf, "owner": "owner",
                                       "input": {"message": "api"}, "source": "api"})) == "error"
    with db.session() as session:
        hook_run = session.get(Run, hook_rid)
        assert json.loads(hook_run.events)[-1]["error"]["code"] == "STORAGE_TRIGGER_UNAVAILABLE"

    adhoc_evs = _ws_run(client, workflow=_workflow_payload("Adhoc", collection_id=team_cid, file_id=txt["id"]),
                        inputs={"message": "adhoc"})
    assert adhoc_evs[-1]["type"] == "error" and adhoc_evs[-1]["error"]["code"] == "STORAGE_GRANT_DENIED"

    for lang in ("python", "typescript"):
        exp = client.get(f"/api/workflows/{wf}/export/{lang}", headers=auth("owner"))
        assert exp.status_code == 200, exp.text
        code = exp.text
        assert team_cid not in code and txt["id"] not in code
        assert "STORAGE_COLLECTION_1" in code and "STORAGE_FILE_1_ID" in code


def test_unsupported_oversized_deleted_pending_and_validation_errors(client, storage, db, monkeypatch):
    cid = _create_collection(client, name="EdgeCases")
    png = _upload(client, cid, b"\x89PNG\r\n\x1a\n", name="shot.png", mime="image/png")
    bad_utf8 = _upload(client, cid, b"\xff\xfe\x00\x00", name="bad.txt", mime="text/plain")
    big = _upload(client, cid, b"a" * 2048, name="big.txt", mime="text/plain")
    deleted = _upload(client, cid, b"gone", name="gone.txt", mime="text/plain")
    assert client.delete(f"{BASE}/{cid}/files/{deleted['id']}", headers=auth("owner")).status_code == 200

    pending_id = uuid4().hex
    with db.session() as session:
        session.add(StorageFile(
            id=pending_id, collection_id=cid, uploaded_by="owner", name="pending.txt", name_key="pending.txt",
            content_type="text/plain", size=4, digest="", backend="fs", location="", status="pending", created=time(),
        ))
        session.commit()

    wf = _save_workflow(
        client,
        _workflow_payload("Edge WF", collection_id=cid, source="input", field="fid",
                          extra_state=[{"name": "fid", "type": "string"}]),
    )
    assert client.put(f"{BASE}/{cid}/access/grants/{wf}", headers=auth("owner")).status_code == 200

    for bad_id, code in [
        (png["id"], "STORAGE_FILE_UNSUPPORTED"),
        (bad_utf8["id"], "STORAGE_FILE_UNSUPPORTED"),
        (deleted["id"], "STORAGE_FILE_NOT_FOUND"),
        (pending_id, "STORAGE_FILE_NOT_FOUND"),
    ]:
        evs = _ws_run(client, workflow_id=wf, inputs={"message": "test", "fid": bad_id})
        assert evs[-1]["type"] == "error" and evs[-1]["error"]["code"] == code

    monkeypatch.setenv("STUDIO_STORAGE_READ_MAX_KB", "1")
    big_evs = _ws_run(client, workflow_id=wf, inputs={"message": "test", "fid": big["id"]})
    assert big_evs[-1]["type"] == "error" and big_evs[-1]["error"]["code"] == "STORAGE_FILE_TOO_LARGE"

    # Validator checks config and field types.
    invalid_cfg = _workflow_payload("BadCfg", collection_id="", source="file", file_id="")
    assert [e.code for e in validate(invalid_cfg)] == ["STORAGE_FILE_CONFIG_INVALID"]
    unknown_field = _workflow_payload("UnknownField", collection_id=cid, source="input", field="missing")
    assert [e.code for e in validate(unknown_field)] == ["STORAGE_FILE_FIELD_UNKNOWN"]
    wrong_type = _workflow_payload("WrongType", collection_id=cid, source="input", field="num",
                                   extra_state=[{"name": "num", "type": "number"}])
    assert [e.code for e in validate(wrong_type)] == ["STORAGE_FILE_FIELD_NOT_STRING"]


def test_grant_migration_guards_existing_grants(client, storage, db):
    cid = _create_collection(client, name="Migrated")
    wf = _save_workflow(client, _workflow_payload("Mig WF", collection_id=cid, source="input", field="message"))
    assert client.put(f"{BASE}/{cid}/access/grants/{wf}", headers=auth("owner")).status_code == 200

    cfg = Config()
    cfg.set_main_option("script_location", MIGRATIONS_DIR)

    def downgrade():
        with db.engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "0077_storage_library")

    with pytest.raises(RuntimeError, match="Revoke Storage workflow grants"):
        downgrade()
    assert client.delete(f"{BASE}/{cid}/access/grants/{wf}", headers=auth("owner")).status_code == 200
    downgrade()
    assert "storage_workflow_grants" not in inspect(db.engine).get_table_names()
    db.migrate()
    assert "storage_workflow_grants" in inspect(db.engine).get_table_names()


def test_subgraph_uses_child_grant_and_strips_internal_scope(client, storage, monkeypatch):
    captured: list[str] = []
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(providers.get("openai"), "invoke", _fake_provider(captured))

    cid = _create_collection(client, name="SubgraphDocs")
    txt = _upload(client, cid, b"SECRET-ALPHA-91 child", name="child.txt", mime="text/plain")
    child_id = _save_workflow(client, _workflow_payload("Child", collection_id=cid, file_id=txt["id"]))
    assert client.put(f"{BASE}/{cid}/access/grants/{child_id}", headers=auth("owner")).status_code == 200

    parent_id = _save_workflow(client, {
        "name": "Parent",
        "state": [{"name": "message", "type": "string"}, {"name": "reply", "type": "string"}],
        "nodes": [
            {"id": "s", "type": "start", "position": {"x": 0, "y": 0}, "data": {"label": "Start"}},
            {"id": "sub", "type": "subgraph", "position": {"x": 200, "y": 0}, "data": {"label": "Sub", "workflow_id": child_id}},
            {"id": "e", "type": "end", "position": {"x": 400, "y": 0}, "data": {"label": "End"}},
        ],
        "edges": [{"id": "e1", "source": "s", "target": "sub"}, {"id": "e2", "source": "sub", "target": "e"}],
    })
    evs = _ws_run(client, workflow_id=parent_id, inputs={"message": "via subgraph"})
    assert evs[-1]["type"] == "run_finished", json.dumps(evs[-1])
    assert evs[-1]["state"]["reply"] == "read_ok:marker=True:csv_lines=0"

    saved_child = client.get(f"/api/workflows/{child_id}", headers=auth("owner")).json()["data"]
    assert "_storage_scope" not in json.dumps(saved_child)
