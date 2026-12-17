"""End-to-end tests for /mcp/studio Streamable HTTP Studio Authoring MCP server."""
from __future__ import annotations

import os
import tempfile

os.environ.setdefault("STUDIO_DB", tempfile.mktemp(suffix=".db"))

import asyncio
import base64
from hashlib import sha256
import json
import socket
import threading
import time
from urllib.parse import parse_qs, urlparse
import uuid

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import pytest
import uvicorn

from app.api.deps import studio_mcp_service
from app.core.errors import AppError
from app.engine.studio_mcp_schemas import TOOLS
from app.main import app
from app.services import demo_service


@pytest.fixture(scope="module")
def base():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    th.join(10)


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_user(base: str, prefix: str = "smcp") -> tuple[str, str, str]:
    with httpx.Client(base_url=base) as c:
        jwt = c.post("/api/auth/register", json={"email": f"{prefix}-{uuid.uuid4().hex[:6]}@example.com", "password": "secret12"}).json()["data"]["token"]
        uid = c.get("/api/me", headers=_headers(jwt)).json()["data"]["id"]
        pat = c.post("/api/me/tokens", json={"name": f"cli-{uuid.uuid4().hex[:6]}"}, headers=_headers(jwt)).json()["data"]["token"]
    return jwt, pat, uid


def _oauth_token(base: str, jwt: str, scope: str) -> str:
    verifier = "verifier_" + "a" * 45
    challenge = base64.urlsafe_b64encode(sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    with httpx.Client(base_url=base) as c:
        reg = c.post("/api/oauth/register", json={
            "client_name": "Studio Test App",
            "redirect_uris": ["http://127.0.0.1:45555/cb"],
            "scope": scope,
        }).json()
        dec = c.post("/api/oauth/authorize/decision", json={
            "decision": "approve",
            "client_id": reg["client_id"],
            "redirect_uri": "http://127.0.0.1:45555/cb",
            "response_type": "code",
            "scope": scope,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }, headers=_headers(jwt)).json()["data"]
        code = parse_qs(urlparse(dec["redirect_to"]).query)["code"][0]
        tok = c.post("/api/oauth/token", data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "http://127.0.0.1:45555/cb",
            "client_id": reg["client_id"],
            "code_verifier": verifier,
        }).json()
        return tok["access_token"]


def _session(base: str, token: str, fn):
    async def go():
        async with httpx.AsyncClient(headers=_headers(token), timeout=60) as http:
            async with streamable_http_client(f"{base}/mcp/studio", http_client=http) as (reader, writer, _):
                async with ClientSession(reader, writer) as s:
                    await s.initialize()
                    return await fn(s)

    return asyncio.run(go())


def _payload(res) -> dict:
    return json.loads(res.content[0].text)


def test_unauthenticated_returns_www_authenticate_challenge(base):
    with httpx.Client(base_url=base) as c:
        res = c.post("/mcp/studio", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert res.status_code == 401
    www = res.headers.get("www-authenticate", "")
    assert "resource_metadata=" in www and "/.well-known/oauth-protected-resource/mcp/studio" in www


def test_pat_studio_authoring_lifecycle_non_destructive_and_secret_safe(base):
    jwt, pat, _uid = _register_user(base, "author")
    raw_secret = "sk-super-secret-value-never-leak"
    with httpx.Client(base_url=base) as c:
        cred = c.post("/api/credentials", json={
            "name": "OpenAI Test",
            "provider": "openai",
            "api_key": raw_secret,
        }, headers=_headers(jwt))
        assert cred.status_code == 200

    async def flow(s: ClientSession):
        listed = await s.list_tools()
        names = [t.name for t in listed.tools]
        assert set(names) == {t["name"] for t in TOOLS}
        assert len(names) == 24
        assert not any("delete" in n or "remove" in n or "revoke" in n for n in names)

        caps = _payload(await s.call_tool("studio_get_capabilities", {}))
        assert "llm" in caps["node_types"] and "dataset" in caps["node_types"]
        assert "storage" in caps["node_types"]
        assert ".md" in caps["storage"]["supported_text_extensions"]
        assert "condition_paths" in caps["conventions"] and "chat_context" in caps["conventions"]

        resources = _payload(await s.call_tool("studio_list_resources", {"kind": "all"}))
        assert raw_secret not in json.dumps(resources)
        assert resources["credentials"][0]["name"] == "OpenAI Test"

        tpls = _payload(await s.call_tool("studio_list_templates", {}))
        assert tpls["items"]
        first_tpl = tpls["items"][0]["id"]
        tpl_detail = _payload(await s.call_tool("studio_get_template", {"template_id": first_tpl}))
        assert "workflow" in tpl_detail

        applied = _payload(await s.call_tool("studio_apply_template", {"template_id": first_tpl, "name": "MCP Starter Flow"}))
        assert applied["id"]

        # Create dataset, add column, upsert rows, query rows
        ds = _payload(await s.call_tool("studio_create_dataset", {
            "name": f"Leads {uuid.uuid4().hex[:5]}",
            "description": "Created over Studio MCP",
            "columns": [
                {"key": "email", "label": "Email", "kind": "email", "required": True, "unique": True},
                {"key": "status", "label": "Status", "kind": "select", "options": ["new", "qualified"]},
            ],
        }))
        did = ds["id"]
        ds_col = _payload(await s.call_tool("studio_add_dataset_column", {
            "dataset_id": did,
            "revision": ds["revision"],
            "column": {"key": "notes", "label": "Notes", "kind": "text"},
        }))
        assert any(c["key"] == "notes" for c in ds_col["columns"])

        up = _payload(await s.call_tool("studio_upsert_dataset_rows", {
            "dataset_id": did,
            "key": "email",
            "rows": [
                {"email": "ada@example.com", "status": "new", "notes": "first"},
                {"email": "ada@example.com", "status": "qualified", "notes": "updated"},
            ],
        }))
        assert up["inserted"] == 1 and up["updated"] == 1

        queried = _payload(await s.call_tool("studio_query_dataset_rows", {"dataset_id": did, "search": "qualified"}))
        assert len(queried["items"]) == 1

        # Save a custom workflow & validate
        wf_graph = {
            "name": f"MCP Custom {uuid.uuid4().hex[:4]}",
            "state": [{"name": "query", "type": "string", "reducer": "replace"}],
            "nodes": [
                {"id": "s1", "type": "start", "position": {"x": 40, "y": 100}, "data": {"label": "Start"}},
                {"id": "e1", "type": "end", "position": {"x": 300, "y": 100}, "data": {"label": "End"}},
            ],
            "edges": [{"id": "edge1", "source": "s1", "target": "e1"}],
        }
        val_ok = _payload(await s.call_tool("studio_validate_workflow", {"workflow": wf_graph}))
        assert val_ok["valid"] is True

        saved = _payload(await s.call_tool("studio_save_workflow", {"workflow": wf_graph}))
        wid = saved["id"]

        listed_wfs = _payload(await s.call_tool("studio_list_workflows", {}))
        assert any(item["id"] == wid for item in listed_wfs["items"])
        fetched_wf = _payload(await s.call_tool("studio_get_workflow", {"workflow_id": wid}))
        assert fetched_wf["id"] == wid
        exported = _payload(await s.call_tool("studio_export_workflow", {"workflow_id": wid, "language": "python"}))
        assert "def " in exported["code"]

        listed_ds = _payload(await s.call_tool("studio_list_datasets", {}))
        assert any(item["id"] == did for item in listed_ds["items"])

        # Non-destructive grant: allow_delete must always stay False
        grant = _payload(await s.call_tool("studio_grant_workflow_dataset", {
            "dataset_id": did,
            "workflow_id": wid,
            "permission": "read_write",
        }))
        assert grant["permission"] == "read_write" and grant["allow_delete"] is False

        ds_after = _payload(await s.call_tool("studio_get_dataset", {"dataset_id": did}))
        assert ds_after["grants"][0]["allow_delete"] is False

        # Run test suite (creates a case & runs offline mock)
        suite_res = _payload(await s.call_tool("studio_run_workflow_tests", {
            "workflow_id": wid,
            "mock": True,
            "create_case": {
                "name": "Completes ok",
                "input": {"query": "hello"},
                "answers": {},
                "checks": [{"kind": "status", "value": "ok"}],
            },
        }))
        sid = suite_res["suite"]["id"]
        polled = _payload(await s.call_tool("studio_run_workflow_tests", {"workflow_id": wid, "suite_id": sid}))
        assert polled["id"] == sid
        return wid

    wid = _session(base, pat, flow)
    assert wid

    # Cross-user RBAC isolation: second user cannot open first user's workflow
    _jwt2, pat2, _uid2 = _register_user(base, "other")

    async def other_flow(s: ClientSession):
        res = await s.call_tool("studio_get_workflow", {"workflow_id": wid})
        assert res.isError is True and _payload(res)["error"]["code"] == "WORKFLOW_NOT_FOUND"

    _session(base, pat2, other_flow)


def test_oauth_read_only_token_blocks_write_tools(base):
    jwt, _pat, _uid = _register_user(base, "oat")
    oat = _oauth_token(base, jwt, "studio:read")

    async def check(s: ClientSession):
        caps = await s.call_tool("studio_get_capabilities", {})
        assert caps.isError is False
        blocked = await s.call_tool("studio_create_dataset", {
            "name": "Blocked",
            "columns": [{"key": "title", "label": "Title", "kind": "text"}],
        })
        assert blocked.isError is True and _payload(blocked)["error"]["code"] == "OAUTH_SCOPE_REQUIRED"

    _session(base, oat, check)


def test_demo_visitor_cannot_call_studio_write_tools(monkeypatch):
    monkeypatch.setenv("STUDIO_DEMO_MODE", "true")
    svc = studio_mcp_service()
    caps = svc.call_tool(demo_service.VISITOR_ID, {"studio:read", "studio:write"}, "studio_get_capabilities", {})
    assert "node_types" in caps
    with pytest.raises(AppError) as exc:
        svc.call_tool(
            demo_service.VISITOR_ID,
            {"studio:read", "studio:write"},
            "studio_save_workflow",
            {"workflow": {"name": "Blocked", "nodes": [], "edges": [], "state": []}},
        )
    assert exc.value.code == "DEMO_READ_ONLY"
    for tool_name, payload in (
        ("studio_create_storage_collection", {"name": "Blocked"}),
        ("studio_upload_storage_text_file", {"collection_id": "c1", "name": "a.txt", "content": "hi"}),
        ("studio_grant_storage_workflow", {"collection_id": "c1", "workflow_id": "w1", "permission": "read"}),
    ):
        with pytest.raises(AppError) as storage_exc:
            svc.call_tool(demo_service.VISITOR_ID, {"studio:read", "studio:write"}, tool_name, payload)
        assert storage_exc.value.code == "DEMO_READ_ONLY"


def test_studio_mcp_storage_authoring_and_isolation(base, monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(tmp_path / "mcp-storage"))
    monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "fs")

    jwt, pat, _uid = _register_user(base, "stowner")
    wf_graph = {
        "name": f"MCP Storage Flow {uuid.uuid4().hex[:4]}",
        "state": [{"name": "query", "type": "string", "reducer": "replace"}],
        "nodes": [
            {"id": "s1", "type": "start", "position": {"x": 40, "y": 100}, "data": {"label": "Start"}},
            {"id": "e1", "type": "end", "position": {"x": 300, "y": 100}, "data": {"label": "End"}},
        ],
        "edges": [{"id": "edge1", "source": "s1", "target": "e1"}],
    }

    async def author_flow(s: ClientSession):
        saved_wf = _payload(await s.call_tool("studio_save_workflow", {"workflow": wf_graph}))
        wid = saved_wf["id"]

        created = _payload(await s.call_tool("studio_create_storage_collection", {"name": f"Docs {uuid.uuid4().hex[:5]}"}))
        cid = created["id"]

        collections = _payload(await s.call_tool("studio_list_storage_collections", {}))
        assert any(item["id"] == cid for item in collections["items"])

        md = _payload(await s.call_tool("studio_upload_storage_text_file", {
            "collection_id": cid,
            "name": "playbook.md",
            "content": "# Playbook\nAlways triage first.\n",
            "upload_key": "playbook-v1",
        }))
        md_retry = _payload(await s.call_tool("studio_upload_storage_text_file", {
            "collection_id": cid,
            "name": "playbook.md",
            "content": "# Playbook\nAlways triage first.\n",
            "upload_key": "playbook-v1",
        }))
        assert md_retry["id"] == md["id"]

        conflict = await s.call_tool("studio_upload_storage_text_file", {
            "collection_id": cid,
            "name": "playbook.md",
            "content": "# Playbook\nDifferent body\n",
            "upload_key": "playbook-v1",
        })
        assert conflict.isError is True and _payload(conflict)["error"]["code"] == "STORAGE_UPLOAD_KEY_CONFLICT"

        js = _payload(await s.call_tool("studio_upload_storage_text_file", {
            "collection_id": cid,
            "name": "rules.json",
            "content": {"tier": "vip", "priority": 1},
        }))
        assert js["content_type"] == "application/json"

        bad_ext = await s.call_tool("studio_upload_storage_text_file", {
            "collection_id": cid,
            "name": "malware.exe",
            "content": "nope",
        })
        assert bad_ext.isError is True and _payload(bad_ext)["error"]["code"] == "STORAGE_FILE_UNSUPPORTED"

        too_big = await s.call_tool("studio_upload_storage_text_file", {
            "collection_id": cid,
            "name": "huge.txt",
            "content": "a" * (1024 * 1024 + 10),
        })
        assert too_big.isError is True and _payload(too_big)["error"]["code"] == "STORAGE_FILE_TOO_LARGE"

        listed = _payload(await s.call_tool("studio_list_storage_files", {"collection_id": cid, "q": "play"}))
        assert [item["id"] for item in listed["items"]] == [md["id"]]

        read_md = _payload(await s.call_tool("studio_read_storage_file", {"collection_id": cid, "file_id": md["id"]}))
        assert read_md["file"]["name"] == "playbook.md"
        assert "Always triage first." in read_md["text"]

        grant = _payload(await s.call_tool("studio_grant_storage_workflow", {
            "collection_id": cid,
            "workflow_id": wid,
            "permission": "read_write",
        }))
        assert grant["granted"] is True and grant["permission"] == "read_write" and grant["workflow_id"] == wid
        return cid, wid, md["id"]

    cid, wid, md_id = _session(base, pat, author_flow)

    # REST API binary upload is rejected by studio_read_storage_file; grant is persisted
    with httpx.Client(base_url=base) as c:
        access = c.get(f"/api/storage/collections/{cid}/access", headers=_headers(jwt)).json()["data"]
        assert any(g["workflow_id"] == wid and g["permission"] == "read_write" for g in access["grants"])
        bin_res = c.post(
            f"/api/storage/collections/{cid}/files",
            content=b"\x89PNG\r\n\x1a\n",
            headers={**_headers(jwt), "X-File-Name": "logo.png", "Content-Type": "image/png"},
        )
        assert bin_res.status_code == 201
        bin_id = bin_res.json()["data"]["id"]

    # Read-only OAuth scope allows Storage reads but blocks writes; rejects binary read
    read_oat = _oauth_token(base, jwt, "studio:read")

    async def read_only_flow(s: ClientSession):
        listed = _payload(await s.call_tool("studio_list_storage_files", {"collection_id": cid}))
        assert any(item["id"] == md_id for item in listed["items"])
        bin_read = await s.call_tool("studio_read_storage_file", {"collection_id": cid, "file_id": bin_id})
        assert bin_read.isError is True and _payload(bin_read)["error"]["code"] == "STORAGE_FILE_UNSUPPORTED"
        for tool_name, payload in (
            ("studio_create_storage_collection", {"name": "Blocked"}),
            ("studio_upload_storage_text_file", {"collection_id": cid, "name": "n.txt", "content": "x"}),
            ("studio_grant_storage_workflow", {"collection_id": cid, "workflow_id": wid}),
        ):
            blocked = await s.call_tool(tool_name, payload)
            assert blocked.isError is True and _payload(blocked)["error"]["code"] == "OAUTH_SCOPE_REQUIRED"

    _session(base, read_oat, read_only_flow)

    # Cross-user isolation: outsider cannot see or mutate owner's collection
    _jwt2, pat2, _uid2 = _register_user(base, "stother")

    async def outsider_flow(s: ClientSession):
        for tool_name, payload in (
            ("studio_list_storage_files", {"collection_id": cid}),
            ("studio_read_storage_file", {"collection_id": cid, "file_id": md_id}),
            ("studio_upload_storage_text_file", {"collection_id": cid, "name": "x.txt", "content": "no"}),
            ("studio_grant_storage_workflow", {"collection_id": cid, "workflow_id": wid}),
        ):
            denied = await s.call_tool(tool_name, payload)
            assert denied.isError is True and _payload(denied)["error"]["code"] == "STORAGE_COLLECTION_NOT_FOUND"

    _session(base, pat2, outsider_flow)
