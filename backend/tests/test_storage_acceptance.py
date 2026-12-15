"""End-to-end Storage MVP acceptance, authorization, disablement, and recovery tests."""
import asyncio
import json
import os
import shutil
import sqlite3
import tarfile
from pathlib import Path
from time import time
from urllib.parse import quote
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

from app.api import deps
from app.engine import providers
from app.main import app
from app.models import Base, ChatAttachment, Run
from app.models.database import Database, sqlite_file
from app.services.job_queue import InMemoryJobQueue
from app.services.run_worker import RunWorker
from app.storage import library
from app.storage.library import object_key
from test_datasets import auth, client, error  # noqa: F401
from test_identity_migration import db  # noqa: F401

BASE = "/api/storage/collections"
S3 = {
    key: os.environ.get(f"STUDIO_TEST_S3_{key}")
    for key in ("ENDPOINT", "BUCKET", "ACCESS_KEY_ID", "SECRET_ACCESS_KEY")
}


def _create_collection(client: TestClient, name: str, team_id: str | None = None, user: str = "owner") -> str:
    res = client.post(BASE, headers=auth(user), json={"name": name, "team_id": team_id})
    assert res.status_code == 201, res.text
    return res.json()["data"]["id"]


def _upload(client: TestClient, cid: str, data: bytes, *, name: str, mime: str, user: str = "owner") -> dict:
    res = client.post(
        f"{BASE}/{cid}/files",
        content=data,
        headers={**auth(user), "X-File-Name": quote(name), "Content-Type": mime},
    )
    assert res.status_code == 201, res.text
    return res.json()["data"]


def _workflow_payload(
    name: str,
    *,
    collection_id: str,
    source: str = "file",
    file_id: str = "",
    field: str = "",
    extra_state=None,
) -> dict:
    storage_file: dict = {"collection_id": collection_id, "source": source}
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
                    "prompt": "{{state.message}}",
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


def _save_workflow(client: TestClient, payload: dict, user: str = "owner") -> str:
    res = client.post("/api/workflows", headers=auth(user), json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]["id"]


def _ws_run(client: TestClient, *, workflow_id: str, inputs: dict | None = None, user: str = "owner") -> list[dict]:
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


def _content_deriving_provider(captured: list[str]):
    def invoke(prompt, model, cred, on_token, images=None):
        captured.append(prompt)
        north_total = "4200" if "NORTH-REVENUE-4200" in prompt else "0"
        has_notes = "NOTE-TOKEN-77" in prompt
        return f"derived:{north_total}:notes={has_notes}", {
            "provider": "openai",
            "model": model,
            "input_tokens": 12,
            "output_tokens": 6,
            "total_tokens": 18,
            "estimated": True,
        }

    return invoke


def _clone_disposable_db(src_db: Database, tmp_path: Path, cleanup: list) -> Database:
    """Create a disposable restored database snapshot for SQLite or PostgreSQL."""
    if src_path := sqlite_file(src_db.url):
        backup_path = tmp_path / "db-backup.sqlite"
        restored_path = tmp_path / f"db-restored-{uuid4().hex[:8]}.sqlite"
        with sqlite3.connect(src_path) as src_conn, sqlite3.connect(backup_path) as bkp_conn:
            src_conn.backup(bkp_conn)
        shutil.copy2(backup_path, restored_path)
        restored = Database(f"sqlite:///{restored_path}")
        cleanup.append(restored.engine.dispose)
        return restored

    name = f"lgs_restore_{uuid4().hex[:8]}"
    admin = create_engine(make_url(src_db.url).set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    restored = Database(make_url(src_db.url).set(database=name).render_as_string(hide_password=False))
    restored.migrate()
    with src_db.engine.connect() as src_conn, restored.engine.begin() as dst_conn:
        for table in reversed(Base.metadata.sorted_tables):
            dst_conn.execute(table.delete())
        for table in Base.metadata.sorted_tables:
            rows = src_conn.execute(select(table)).mappings().all()
            if rows:
                dst_conn.execute(table.insert(), [dict(row) for row in rows])

    def _drop():
        restored.engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()

    cleanup.append(_drop)
    return restored


def _seed_chat_attachment(db: Database, tmp_path: Path) -> tuple[str, Path, bytes]:
    """Create a standalone filesystem chat attachment to verify lifecycle isolation."""
    chat_dir = tmp_path / "chat-attachments"
    attachment_id = uuid4().hex
    payload = b"chat-attachment-sentinel"
    attachment_path = chat_dir / "wf-chat" / "sess-chat" / attachment_id
    attachment_path.parent.mkdir(parents=True, exist_ok=True)
    attachment_path.write_bytes(payload)
    with db.session() as session:
        session.add(
            ChatAttachment(
                id=attachment_id,
                session_id="sess-chat",
                turn_id=None,
                name="chat-doc.txt",
                kind="document",
                mime="text/plain",
                size=len(payload),
                data=b"",
                storage="fs",
                key=f"wf-chat/sess-chat/{attachment_id}",
                text="sentinel",
                text_cut=False,
                created=time(),
            )
        )
        session.commit()
    return attachment_id, attachment_path, payload


def _verify_core_mvp_loop(client: TestClient, db: Database, monkeypatch):
    """Run the full two-workflow, grant revocation, disablement, and scope checks."""
    captured: list[str] = []
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(providers.get("openai"), "invoke", _content_deriving_provider(captured))

    personal_cid = _create_collection(client, "Quarterly Ops")
    _create_collection(client, "Team Support", team_id="support")

    csv_bytes = b"region,marker,total\nNorth,NORTH-REVENUE-4200,4200\n"
    csv_file = _upload(client, personal_cid, csv_bytes, name="quarterly-report.csv", mime="text/csv")
    notes_file = _upload(
        client,
        personal_cid,
        b"NOTE-TOKEN-77\nFollow up on North.\n",
        name="meeting-notes.txt",
        mime="text/plain",
    )
    _upload(client, personal_cid, b'{"env":"accept"}\n', name="manifest.json", mime="application/json")

    wf_static = _save_workflow(
        client,
        _workflow_payload("WF Static Reader", collection_id=personal_cid, source="file", file_id=csv_file["id"]),
    )
    wf_dynamic = _save_workflow(
        client,
        _workflow_payload(
            "WF Dynamic Reader",
            collection_id=personal_cid,
            source="input",
            field="doc_id",
            extra_state=[{"name": "doc_id", "type": "string"}],
        ),
    )

    assert client.put(f"{BASE}/{personal_cid}/access/grants/{wf_static}", headers=auth("owner")).status_code == 200
    assert client.put(f"{BASE}/{personal_cid}/access/grants/{wf_dynamic}", headers=auth("owner")).status_code == 200

    # Both workflows reuse the single uploaded CSV and return content-derived output.
    evs1 = _ws_run(client, workflow_id=wf_static, inputs={"message": "Summarize North total"})
    assert evs1[-1]["type"] == "run_finished", evs1[-1]
    assert evs1[-1]["state"]["reply"] == "derived:4200:notes=False"

    evs2 = _ws_run(
        client,
        workflow_id=wf_dynamic,
        inputs={"message": "Summarize input CSV", "doc_id": csv_file["id"]},
    )
    assert evs2[-1]["type"] == "run_finished", evs2[-1]
    assert evs2[-1]["state"]["reply"] == "derived:4200:notes=False"

    # Workflow B also runs with another authorized TXT file via input field, and as a `test` job.
    evs_notes = _ws_run(
        client,
        workflow_id=wf_dynamic,
        inputs={"message": "Read notes", "doc_id": notes_file["id"]},
    )
    assert evs_notes[-1]["type"] == "run_finished", evs_notes[-1]
    assert evs_notes[-1]["state"]["reply"] == "derived:0:notes=True"

    jobs = InMemoryJobQueue()
    worker = RunWorker(jobs, deps.run_service)
    test_rid = uuid4().hex[:12]
    with db.session() as session:
        session.add(
            Run(
                id=test_rid,
                workflow_id=wf_static,
                input=json.dumps({"message": "Test run"}),
                events="[]",
                status="queued",
                started=time(),
                owner="owner",
                source="test",
            )
        )
        session.commit()
    assert (
        asyncio.run(
            worker.run_job(
                {
                    "run_id": test_rid,
                    "workflow_id": wf_static,
                    "owner": "owner",
                    "input": {"message": "Test run"},
                    "source": "test",
                }
            )
        )
        == "ok"
    )

    # Unsupported triggers and exports fail explicitly.
    for trigger_source in ("api", "chat", "schedule"):
        blocked_rid = uuid4().hex[:12]
        with db.session() as session:
            session.add(
                Run(
                    id=blocked_rid,
                    workflow_id=wf_static,
                    input=json.dumps({"message": "blocked"}),
                    events="[]",
                    status="queued",
                    started=time(),
                    owner="owner",
                    source=trigger_source,
                )
            )
            session.commit()
        assert (
            asyncio.run(
                worker.run_job(
                    {
                        "run_id": blocked_rid,
                        "workflow_id": wf_static,
                        "owner": "owner",
                        "input": {"message": "blocked"},
                        "source": trigger_source,
                    }
                )
            )
            == "error"
        )
        with db.session() as session:
            blocked_run = session.get(Run, blocked_rid)
            assert json.loads(blocked_run.events)[-1]["error"]["code"] == "STORAGE_TRIGGER_UNAVAILABLE"

    monkeypatch.setenv("STUDIO_DEMO_MODE", "true")
    try:
        demo_evs = _ws_run(client, workflow_id=wf_static, inputs={"message": "demo mode"})
        assert demo_evs[-1]["type"] == "error" and demo_evs[-1]["error"]["code"] == "STORAGE_TRIGGER_UNAVAILABLE"
        monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "0")
        assert client.get("/api/health").json()["data"]["storage_enabled"] is False
        disabled_demo_evs = _ws_run(client, workflow_id=wf_static, inputs={"message": "demo disabled"})
        assert disabled_demo_evs[-1]["type"] == "error" and disabled_demo_evs[-1]["error"]["code"] == "STORAGE_DISABLED"
    finally:
        monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
        monkeypatch.delenv("STUDIO_DEMO_MODE", raising=False)

    for lang in ("python", "typescript"):
        exp = client.get(f"/api/workflows/{wf_static}/export/{lang}", headers=auth("owner"))
        assert exp.status_code == 200, exp.text
        code = exp.text
        assert personal_cid not in code and notes_file["id"] not in code
        assert "STORAGE_COLLECTION_1" in code and "STORAGE_FILE_1_ID" in code

    # Raw file markers must never be persisted into run traces, final_state, or checkpoints.
    assert any("NORTH-REVENUE-4200" in prompt for prompt in captured)
    with db.session() as session:
        for run in session.scalars(select(Run)):
            assert "NORTH-REVENUE-4200" not in (run.events or "")
            assert "NORTH-REVENUE-4200" not in (run.final_state or "")
            assert "NORTH-REVENUE-4200" not in (run.checkpoint or "")

    # Revoking Workflow A denies Workflow A while keeping Workflow B working.
    assert client.delete(f"{BASE}/{personal_cid}/access/grants/{wf_static}", headers=auth("owner")).status_code == 200
    denied_static = _ws_run(client, workflow_id=wf_static, inputs={"message": "after revoke"})
    assert denied_static[-1]["type"] == "error" and denied_static[-1]["error"]["code"] == "STORAGE_GRANT_DENIED"
    still_ok = _ws_run(
        client,
        workflow_id=wf_dynamic,
        inputs={"message": "still granted", "doc_id": csv_file["id"]},
    )
    assert still_ok[-1]["type"] == "run_finished" and still_ok[-1]["state"]["reply"] == "derived:4200:notes=False"

    # Re-grant both so recovery can verify both workflows again.
    assert client.put(f"{BASE}/{personal_cid}/access/grants/{wf_static}", headers=auth("owner")).status_code == 200

    return {
        "cid": personal_cid,
        "csv_file": csv_file,
        "csv_bytes": csv_bytes,
        "wf_static": wf_static,
        "wf_dynamic": wf_dynamic,
    }


def test_storage_mvp_acceptance_and_fs_backup_restore(client, db, tmp_path, monkeypatch):
    library._build.cache_clear()
    deps._attachment_stores.cache_clear()
    fs_root = tmp_path / "storage-fs"
    chat_root = tmp_path / "chat-attachments"
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "fs")
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(fs_root))
    monkeypatch.setenv("STUDIO_ATTACHMENT_STORAGE", "fs")
    monkeypatch.setenv("STUDIO_ATTACHMENT_FS_PATH", str(chat_root))

    cleanup = []
    try:
        chat_id, chat_path, chat_payload = _seed_chat_attachment(db, tmp_path)
        state = _verify_core_mvp_loop(client, db, monkeypatch)

        # Disabling Storage turns off routes/health but leaves stored metadata, bytes, and chat attachments untouched.
        monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "0")
        assert client.get("/api/health").json()["data"]["storage_enabled"] is False
        error(client.get(f"{BASE}/{state['cid']}", headers=auth("owner")), 404, "STORAGE_DISABLED")
        assert (fs_root / object_key(state["csv_file"]["id"])).is_file()
        assert chat_path.read_bytes() == chat_payload

        monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
        assert client.get("/api/health").json()["data"]["storage_enabled"] is True

        # Rehearse disposable backup and restore of database + filesystem Storage archive.
        archive_path = tmp_path / "storage-fs-backup.tar.gz"
        with tarfile.open(archive_path, "w:gz") as tar:
            tar.add(fs_root, arcname="storage-fs")
        restored_db = _clone_disposable_db(db, tmp_path, cleanup)

        # Losing Storage bytes while database metadata stays intact must fail reads explicitly.
        shutil.rmtree(fs_root)
        fs_root.mkdir(parents=True, exist_ok=True)
        missing_run = _ws_run(client, workflow_id=state["wf_static"], inputs={"message": "bytes gone"})
        assert missing_run[-1]["type"] == "error" and missing_run[-1]["error"]["code"] == "STORAGE_FILE_NOT_FOUND"
        assert chat_path.read_bytes() == chat_payload

        # Restoring files to a mismatched path without migrating records fails with STORAGE_BACKEND_UNAVAILABLE.
        relocated_dir = tmp_path / "relocated"
        relocated_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive_path, "r:gz") as tar:
            tar.extractall(relocated_dir, filter="data")
        monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(relocated_dir / "storage-fs"))
        library._build.cache_clear()
        error(
            client.get(f"{BASE}/{state['cid']}/files/{state['csv_file']['id']}/download", headers=auth("owner")),
            503,
            "STORAGE_BACKEND_UNAVAILABLE",
        )

        # Restore into the preserved STUDIO_STORAGE_FS_PATH alongside the restored database.
        shutil.rmtree(fs_root)
        with tarfile.open(archive_path, "r:gz") as tar:
            tar.extractall(tmp_path, filter="data")
        monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(fs_root))
        library._build.cache_clear()
        monkeypatch.setattr(deps, "get_db", lambda: restored_db)
        restored_client = TestClient(app)

        dl = restored_client.get(
            f"{BASE}/{state['cid']}/files/{state['csv_file']['id']}/download",
            headers=auth("owner"),
        )
        assert dl.status_code == 200 and dl.content == state["csv_bytes"]

        recovered1 = _ws_run(restored_client, workflow_id=state["wf_static"], inputs={"message": "after restore 1"})
        recovered2 = _ws_run(
            restored_client,
            workflow_id=state["wf_dynamic"],
            inputs={"message": "after restore 2", "doc_id": state["csv_file"]["id"]},
        )
        assert recovered1[-1]["type"] == "run_finished" and recovered1[-1]["state"]["reply"] == "derived:4200:notes=False"
        assert recovered2[-1]["type"] == "run_finished" and recovered2[-1]["state"]["reply"] == "derived:4200:notes=False"

        with restored_db.session() as session:
            assert session.get(ChatAttachment, chat_id) is not None
        assert chat_path.read_bytes() == chat_payload
    finally:
        library._build.cache_clear()
        deps._attachment_stores.cache_clear()
        for fn in cleanup:
            fn()


def test_storage_mvp_acceptance_and_s3_backup_restore(client, db, tmp_path, monkeypatch):
    if not S3["ENDPOINT"] or not S3["BUCKET"]:
        pytest.skip("set STUDIO_TEST_S3_ENDPOINT and STUDIO_TEST_S3_BUCKET")

    import boto3
    from botocore.config import Config

    library._build.cache_clear()
    prefix = f"accept-{uuid4().hex}"
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "s3")
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(tmp_path / "unused-fs"))
    monkeypatch.setenv("STUDIO_STORAGE_S3_PREFIX", prefix)
    monkeypatch.setenv("STUDIO_STORAGE_S3_REGION", "us-east-1")
    monkeypatch.setenv("STUDIO_STORAGE_S3_PATH_STYLE", "1")
    for key, value in S3.items():
        if value is not None:
            monkeypatch.setenv(f"STUDIO_STORAGE_S3_{key}", value)

    s3_client = boto3.client(
        "s3",
        endpoint_url=S3["ENDPOINT"],
        region_name="us-east-1",
        aws_access_key_id=S3["ACCESS_KEY_ID"],
        aws_secret_access_key=S3["SECRET_ACCESS_KEY"],
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )
    library_prefix = f"{prefix}/storage-library/"
    cleanup = []

    def _clear_prefix():
        listed = s3_client.list_objects_v2(Bucket=S3["BUCKET"], Prefix=library_prefix)
        keys = [{"Key": obj["Key"]} for obj in listed.get("Contents") or []]
        if keys:
            s3_client.delete_objects(Bucket=S3["BUCKET"], Delete={"Objects": keys})

    try:
        state = _verify_core_mvp_loop(client, db, monkeypatch)

        # Back up database and every Storage object under <prefix>/storage-library/.
        restored_db = _clone_disposable_db(db, tmp_path, cleanup)
        listed = s3_client.list_objects_v2(Bucket=S3["BUCKET"], Prefix=library_prefix)
        backed_up: list[tuple[str, bytes, str]] = []
        for obj in listed.get("Contents") or []:
            res = s3_client.get_object(Bucket=S3["BUCKET"], Key=obj["Key"])
            backed_up.append((obj["Key"], res["Body"].read(), res.get("ContentType") or "application/octet-stream"))
        assert backed_up

        # Delete objects from MinIO to confirm DB metadata alone is insufficient.
        _clear_prefix()
        missing_run = _ws_run(client, workflow_id=state["wf_static"], inputs={"message": "s3 objects gone"})
        assert missing_run[-1]["type"] == "error" and missing_run[-1]["error"]["code"] == "STORAGE_FILE_NOT_FOUND"

        # Restore objects back into the same prefix and attach a fresh client to the restored database.
        for key, body, content_type in backed_up:
            s3_client.put_object(Bucket=S3["BUCKET"], Key=key, Body=body, ContentType=content_type)
        library._build.cache_clear()
        monkeypatch.setattr(deps, "get_db", lambda: restored_db)
        restored_client = TestClient(app)

        dl = restored_client.get(
            f"{BASE}/{state['cid']}/files/{state['csv_file']['id']}/download",
            headers=auth("owner"),
        )
        assert dl.status_code == 200 and dl.content == state["csv_bytes"]

        recovered1 = _ws_run(restored_client, workflow_id=state["wf_static"], inputs={"message": "s3 restore 1"})
        recovered2 = _ws_run(
            restored_client,
            workflow_id=state["wf_dynamic"],
            inputs={"message": "s3 restore 2", "doc_id": state["csv_file"]["id"]},
        )
        assert recovered1[-1]["type"] == "run_finished" and recovered1[-1]["state"]["reply"] == "derived:4200:notes=False"
        assert recovered2[-1]["type"] == "run_finished" and recovered2[-1]["state"]["reply"] == "derived:4200:notes=False"
    finally:
        _clear_prefix()
        library._build.cache_clear()
        for fn in cleanup:
            fn()
