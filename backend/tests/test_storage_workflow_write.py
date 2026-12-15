"""Workflow Storage node read/list/write, Agent Storage tool, grant permission, and migration tests."""
import asyncio
import json
from urllib.parse import quote

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select

from app.api import deps
from app.engine import providers, templates
from app.engine.validator import validate
from app.models import Run, StorageCollection, StorageWorkflowGrant
from app.models.database import MIGRATIONS_DIR
from test_datasets import auth, client, error  # noqa: F401
from test_identity_migration import db  # noqa: F401

BASE = "/api/storage/collections"


@pytest.fixture
def storage(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(tmp_path / "library"))
    monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "fs")
    monkeypatch.delenv("STUDIO_STORAGE_S3_BUCKET", raising=False)


def _create_collection(client, name="Workspace", team_id=None, user="owner") -> str:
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


def _save_workflow(client, payload: dict, user="owner") -> str:
    res = client.post("/api/workflows", headers=auth(user), json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]["id"]


def _grant(client, cid: str, wid: str, permission: str | None = None, user="owner"):
    kwargs = {"headers": auth(user)}
    if permission is not None:
        kwargs["json"] = {"permission": permission}
    return client.put(f"{BASE}/{cid}/access/grants/{wid}", **kwargs)


def _ws_run(client, *, workflow_id: str | None = None, inputs: dict | None = None, user: str = "owner") -> list[dict]:
    token = auth(user)["Authorization"].split(" ", 1)[1]
    events = []
    with client.websocket_connect(f"/ws/run?token={token}") as ws:
        ws.send_json({"workflow_id": workflow_id, "input": inputs or {}})
        while True:
            ev = ws.receive_json()
            events.append(ev)
            if ev["type"] in ("run_finished", "error", "run_cancelled", "run_waiting"):
                break
    return events


def _storage_node_workflow(name: str, *, node_data: dict, extra_state=None) -> dict:
    state = [{"name": "message", "type": "string"}, {"name": "result", "type": "object"}]
    if extra_state:
        state.extend(extra_state)
    return {
        "name": name,
        "state": state,
        "nodes": [
            {"id": "s", "type": "start", "position": {"x": 0, "y": 0}, "data": {"label": "Start"}},
            {"id": "st", "type": "storage", "position": {"x": 200, "y": 0}, "data": {"label": "Storage", **node_data}},
            {"id": "e", "type": "end", "position": {"x": 400, "y": 0}, "data": {"label": "End"}},
        ],
        "edges": [
            {"id": "e1", "source": "s", "target": "st"},
            {"id": "e2", "source": "st", "target": "e"},
        ],
    }


def _agent_storage_workflow(name: str, *, collection_id: str, operations: list[str]) -> dict:
    return {
        "name": name,
        "state": [{"name": "message", "type": "string"}, {"name": "answer", "type": "string"}],
        "nodes": [
            {"id": "s", "type": "start", "position": {"x": 0, "y": 0}, "data": {"label": "Start"}},
            {
                "id": "ag",
                "type": "agent",
                "position": {"x": 200, "y": 0},
                "data": {
                    "label": "Agent",
                    "model": "gpt-4o-mini",
                    "prompt": "{{state.message}}",
                    "output_field": "answer",
                    "tools": [{
                        "name": "storage_files",
                        "description": "Manage files in Storage",
                        "source": "storage",
                        "collection_id": collection_id,
                        "operations": operations,
                    }],
                },
            },
            {"id": "e", "type": "end", "position": {"x": 400, "y": 0}, "data": {"label": "End"}},
        ],
        "edges": [
            {"id": "e1", "source": "s", "target": "ag"},
            {"id": "e2", "source": "ag", "target": "e"},
        ],
    }


def test_grant_permissions_migration_and_matrix(client, storage, db):
    cid = _create_collection(client, name="PermDocs")
    existing = _upload(client, cid, b'{"env":"prod"}\n', name="settings.json", mime="application/json")
    _upload(client, cid, b"# Handbook\nLine 1\n", name="guide.md", mime="text/markdown")

    read_wf = _save_workflow(
        client,
        _storage_node_workflow(
            "Reader",
            node_data={
                "collection_id": cid, "operation": "read_file",
                "source": "file", "file_id": existing["id"], "output_field": "result",
            },
        ),
    )
    list_wf = _save_workflow(
        client,
        _storage_node_workflow(
            "Lister",
            node_data={"collection_id": cid, "operation": "list_files", "query": "guide", "limit": 10, "output_field": "result"},
        ),
    )
    write_wf = _save_workflow(
        client,
        _storage_node_workflow(
            "Writer",
            node_data={
                "collection_id": cid, "operation": "write_file",
                "filename": "{{state.message}}.md", "content": "# Report\n\nBody text", "output_field": "result",
            },
        ),
    )

    # Default PUT grant creates a read grant.
    res = _grant(client, cid, read_wf)
    assert res.status_code == 200 and res.json()["data"]["permission"] == "read"
    assert _grant(client, cid, list_wf, "write").json()["data"]["permission"] == "write"
    assert _grant(client, cid, write_wf, "read").json()["data"]["permission"] == "read"

    # Read grant reads JSON cleanly.
    evs = _ws_run(client, workflow_id=read_wf, inputs={"message": "go"})
    assert evs[-1]["type"] == "run_finished", evs[-1]
    assert evs[-1]["state"]["result"]["name"] == "settings.json"
    assert '"env":"prod"' in evs[-1]["state"]["result"]["text"]

    # Write-only grant cannot list_files, and read-only grant cannot write_file.
    deny_list = _ws_run(client, workflow_id=list_wf, inputs={"message": "go"})
    assert deny_list[-1]["type"] == "error" and deny_list[-1]["error"]["code"] == "STORAGE_GRANT_DENIED"
    deny_write = _ws_run(client, workflow_id=write_wf, inputs={"message": "summary"})
    assert deny_write[-1]["type"] == "error" and deny_write[-1]["error"]["code"] == "STORAGE_GRANT_DENIED"

    # Upgrade grants to read_write and verify list + write succeed.
    assert _grant(client, cid, list_wf, "read_write").json()["data"]["permission"] == "read_write"
    assert _grant(client, cid, write_wf, "write").json()["data"]["permission"] == "write"

    evs_list = _ws_run(client, workflow_id=list_wf, inputs={"message": "go"})
    assert evs_list[-1]["type"] == "run_finished"
    assert [it["name"] for it in evs_list[-1]["state"]["result"]["items"]] == ["guide.md"]

    evs_write = _ws_run(client, workflow_id=write_wf, inputs={"message": "daily"})
    assert evs_write[-1]["type"] == "run_finished", evs_write[-1]
    out = evs_write[-1]["state"]["result"]
    assert out["name"] == "daily.md" and out["content_type"] == "text/markdown"
    dl = client.get(f"{BASE}/{cid}/files/{out['file_id']}/download", headers=auth("owner"))
    assert dl.status_code == 200 and dl.text == "# Report\n\nBody text"

    # Downgrade guard blocks non-read grants cleanly, then succeeds after reset.
    cfg = Config()
    cfg.set_main_option("script_location", MIGRATIONS_DIR)
    with pytest.raises(RuntimeError, match="non-read Storage grants"):
        with db.engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "0079_mcp_oauth")

    assert _grant(client, cid, list_wf, "read").status_code == 200
    assert _grant(client, cid, write_wf, "read").status_code == 200
    with db.engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0079_mcp_oauth")
    cols = {col["name"] for col in inspect(db.engine).get_columns("storage_workflow_grants")}
    assert "permission" not in cols
    db.migrate()
    cols = {col["name"] for col in inspect(db.engine).get_columns("storage_workflow_grants")}
    assert "permission" in cols


def test_storage_write_idempotency_dry_run_limits_and_rbac(client, storage, monkeypatch):
    cid = _create_collection(client, name="Writes", team_id="support")

    # Viewer without RESOURCES_MANAGE cannot save a workflow with write_file.
    error(
        client.post(
            "/api/workflows",
            headers=auth("member"),
            json=_storage_node_workflow(
                "ViewerWrite",
                node_data={"collection_id": cid, "operation": "write_file", "filename": "x.txt", "content": "hi", "output_field": "result"},
            ),
        ),
        403,
        "PERMISSION_DENIED",
    )

    wf_json = _save_workflow(
        client,
        _storage_node_workflow(
            "WriteJSON",
            node_data={
                "collection_id": cid, "operation": "write_file",
                "filename": "{{state.name}}", "content": {"ok": True, "note": "{{state.message}}"}, "output_field": "result",
            },
            extra_state=[{"name": "name", "type": "string"}],
        ),
    )
    assert client.put(f"/api/workflows/{wf_json}/team-shares", headers=auth("owner"),
                      json={"team_id": "support", "role": "viewer"}).status_code == 200
    assert _grant(client, cid, wf_json, "write").status_code == 200

    # Shared team viewer still cannot write at runtime even with write grant.
    viewer_evs = _ws_run(client, workflow_id=wf_json, inputs={"name": "out.json", "message": "denied"}, user="member")
    assert viewer_evs[-1]["type"] == "error" and viewer_evs[-1]["error"]["code"] == "STORAGE_GRANT_DENIED"

    # Test dry_run returns simulated metadata without writing any file.
    svc = deps.run_service()
    plan = svc.plan("owner", {"workflow_id": wf_json, "input": {"name": "out.json", "message": "dry"}})
    svc.apply_test(plan, {"mock": True})
    events: list[dict] = []

    async def send(ev):
        events.append(ev)
        return True

    async def listen():
        await asyncio.Future()

    assert asyncio.run(svc.execute(plan, send, listen, "owner")) == "ok"
    finished = next(ev for ev in events if ev["type"] == "run_finished")
    assert finished["state"]["result"]["dry_run"] is True
    assert client.get(f"{BASE}/{cid}/files", headers=auth("owner")).json()["data"]["items"] == []

    # Unsupported extension fails clearly.
    bad_ext = _ws_run(client, workflow_id=wf_json, inputs={"name": "run.exe", "message": "x"})
    assert bad_ext[-1]["type"] == "error" and bad_ext[-1]["error"]["code"] == "STORAGE_FILE_UNSUPPORTED"

    # Demo mode rejects execution.
    monkeypatch.setenv("STUDIO_DEMO_MODE", "1")
    demo_evs = _ws_run(client, workflow_id=wf_json, inputs={"name": "out.json", "message": "hi"})
    assert demo_evs[-1]["type"] == "error" and demo_evs[-1]["error"]["code"] == "STORAGE_TRIGGER_UNAVAILABLE"
    monkeypatch.delenv("STUDIO_DEMO_MODE", raising=False)

    # Idempotent retry on StorageRuntimeService.execute does not create duplicate files.
    svc = deps.storage_runtime_service()
    first = svc.execute(
        actor="owner", workflow_id=wf_json, source="ui", demo=False, dry_run=False,
        run_id="run-idem-1", operation_id="st:1", binding={"collection_id": cid, "operation": "write_file"},
        arguments={"filename": "out.json", "content": {"ok": True}},
    )
    second = svc.execute(
        actor="owner", workflow_id=wf_json, source="ui", demo=False, dry_run=False,
        run_id="run-idem-1", operation_id="st:1", binding={"collection_id": cid, "operation": "write_file"},
        arguments={"filename": "out.json", "content": {"ok": True}},
    )
    assert first["file_id"] == second["file_id"]
    listed = client.get(f"{BASE}/{cid}/files", headers=auth("owner")).json()["data"]["items"]
    assert len(listed) == 1 and listed[0]["id"] == first["file_id"]


def test_agent_storage_tools_trace_redaction_and_metadata(client, storage, db, monkeypatch):
    cid = _create_collection(client, name="AgentDocs")
    existing = _upload(client, cid, b"Seed note", name="seed.txt", mime="text/plain")
    wf = _save_workflow(client, _agent_storage_workflow("AgentStorage", collection_id=cid, operations=["list_files", "read_file", "write_file"]))
    assert _grant(client, cid, wf, "read_write").status_code == 200

    turn = {"n": 0}
    secret_body = "AGENT-SECRET-BODY-99"

    def fake_invoke(messages, tools, model, cred, on_token=None, parallel=None):
        turn["n"] += 1
        if turn["n"] == 1:
            assert any(t["name"] == "storage_files" for t in tools or ())
            return "", [{"id": "c1", "name": "storage_files", "args": {"operation": "write_file", "filename": "agent-note.md", "content": secret_body}}], {}
        if turn["n"] == 2:
            return "", [{"id": "c2", "name": "storage_files", "args": {"operation": "read_file", "file_id": existing["id"]}}], {}
        return "Done managing storage files.", [], {}

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(providers.get("openai"), "invoke_tools", fake_invoke)

    evs = _ws_run(client, workflow_id=wf, inputs={"message": "write and read"})
    assert evs[-1]["type"] == "run_finished", evs[-1]
    assert evs[-1]["state"]["answer"] == "Done managing storage files."

    files = client.get(f"{BASE}/{cid}/files", headers=auth("owner")).json()["data"]["items"]
    assert {f["name"] for f in files} == {"seed.txt", "agent-note.md"}

    with db.session() as session:
        runs = list(session.scalars(select(Run).where(Run.workflow_id == wf)))
        assert len(runs) == 1
        # Trace events must redact write content from args.
        assert secret_body not in (runs[0].events or "")

    # Validation, template sanitization, requirement badges, and workflow code export.
    invalid = _storage_node_workflow("Bad", node_data={"collection_id": cid, "operation": "list_files", "limit": 99, "output_field": "result"})
    assert [e.code for e in validate(invalid)] == ["STORAGE_NODE_CONFIG_INVALID"]
    sanitized = templates.sanitize(_agent_storage_workflow("AgentStorage", collection_id=cid, operations=["read_file"]))
    assert sanitized["nodes"][1]["data"]["tools"][0]["collection_id"] == ""
    assert "storage" in templates.requirements_of(sanitized)

    for lang in ("python", "typescript"):
        exp = client.get(f"/api/workflows/{wf}/export/{lang}", headers=auth("owner"))
        assert exp.status_code == 200, exp.text
        code = exp.text
        assert cid not in code and existing["id"] not in code
        assert "STORAGE_COLLECTION_1" in code

    # Verify subgraph scope markers are stripped on save.
    wf_row = client.get(f"/api/workflows/{wf}", headers=auth("owner")).json()["data"]
    assert "_storage_scope" not in json.dumps(wf_row)
    with db.session() as session:
        assert session.scalar(select(StorageWorkflowGrant).where(StorageWorkflowGrant.collection_id == cid)) is not None
        assert session.scalar(select(StorageCollection).where(StorageCollection.id == cid)) is not None
