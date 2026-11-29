"""Managed Code versions are authorized, immutable and shared by test and run."""
import json
import threading
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_db
from app.core import permissions as P
from app.engine import code_runtime
from app.engine.sandbox import code_images
from app.main import app
from app.repositories.code_environments import CodeEnvironmentRepository

PATH = "/api/code/environments"
SOURCE = 'import { z } from "npm:zod@3.25.76"\nexport function main(state) { return z.string().parse(state.value) }'


def image(digit):
    return "sha256:" + digit * 64


def headers(client):
    login = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "admin123"})
    return {"Authorization": "Bearer " + login.json()["data"]["token"]}


def graph(version):
    return {
        "name": "Managed dependency check",
        "state": [{"name": "value", "type": "string"}, {"name": "out", "type": "string"}],
        "nodes": [
            {"id": "s", "type": "start", "data": {}},
            {"id": "code", "type": "tool", "data": {
                "mode": "code", "language": "typescript", "code": SOURCE,
                "output_field": "out", "environment_version_id": version,
            }},
            {"id": "e", "type": "end", "data": {}},
        ],
        "edges": [{"id": "1", "source": "s", "target": "code"}, {"id": "2", "source": "code", "target": "e"}],
    }


def wait_for_build(client, auth, version, status):
    for _ in range(80):
        rows = client.get(PATH + "/admin", headers=auth).json()["data"]["items"]
        item = next(x for x in rows if x["id"] == version)
        if item["status"] == status:
            return item
        time.sleep(0.025)
    pytest.fail(f"Build did not reach {status}: {item}")


def test_admin_builds_immutable_versions_and_run_uses_saved_pin(monkeypatch):
    monkeypatch.setenv("STUDIO_ENABLE_CODE_NODES", "1")
    monkeypatch.setenv("STUDIO_CODE_RUNTIME", "docker")
    monkeypatch.setenv("STUDIO_ENABLE_CODE_ENVIRONMENTS", "1")
    gate = threading.Event()
    outputs = iter([image("a"), image("b"), code_images.BuildError("Registry did not return the requested package")])
    def build(*_):
        assert gate.wait(5)
        output = next(outputs)
        if isinstance(output, Exception):
            raise output
        return output
    monkeypatch.setattr(code_images, "build_environment", build)

    docker = code_runtime.RUNNERS["docker"]
    monkeypatch.setattr(docker, "problem", lambda _, environment=None: None if environment else "default image not present")
    used = []
    def exchange(_lang, payload, _seconds, _cancel, environment):
        used.append(environment.image)
        return json.dumps({"ok": True, "value": json.loads(payload)["state"]["value"]}), "", 0, ""
    monkeypatch.setattr(docker, "exchange", exchange)

    with TestClient(app) as client:
        auth = headers(client)
        editor_email = f"code-environment-{uuid4().hex[:8]}@example.com"
        editor = client.post("/api/auth/register", json={"email": editor_email, "password": "test-password-123"}).json()["data"]
        editor_auth = {"Authorization": "Bearer " + editor["token"]}

        payload = {"name": f"Validation {uuid4().hex}", "language": "typescript", "packages": ["npm:zod@3.25.76"]}
        assert client.post(PATH, headers=editor_auth, json=payload).status_code == 403
        assert client.get(PATH + "/admin", headers=editor_auth).status_code == 403
        assert client.post(PATH, headers=auth, json={**payload, "packages": ["npm:zod@latest"]}).status_code == 400

        first = client.post(PATH, headers=auth, json=payload)
        assert first.status_code == 202
        v1 = first.json()["data"]
        try:
            assert v1["status"] == "building"
            assert client.post(PATH, headers=auth, json=payload).status_code == 409
            no_pending = client.get(PATH, headers=editor_auth).json()["data"]["items"]
            assert v1["id"] not in {item["id"] for item in no_pending}
        finally:
            gate.set()

        wait_for_build(client, auth, v1["id"], "ready")
        v2 = client.post(PATH, headers=auth, json=payload).json()["data"]
        wait_for_build(client, auth, v2["id"], "ready")
        assert (v1["version"], v2["version"]) == (1, 2)

        failed = client.post(PATH, headers=auth, json=payload).json()["data"]
        assert "Registry" in wait_for_build(client, auth, failed["id"], "failed")["error"]
        catalog = client.get(PATH, headers=editor_auth).json()["data"]["items"]
        same_name = [row for row in catalog if row["name"] == payload["name"]]
        assert [row["id"] for row in same_name] == [v2["id"], v1["id"]]
        assert all("error" not in item and "image" not in item for item in same_name)

        test = {"language": "typescript", "source": SOURCE, "state": {"value": "tested"}}
        r = client.post("/api/code/test", headers=auth, json={**test, "environment_version_id": v1["id"]})
        assert r.json()["data"]["value"] == "tested"
        r = client.post("/api/code/test", headers=auth, json={**test, "environment_version_id": failed["id"]})
        assert r.json()["error"]["code"] == "CODE_ENVIRONMENT_UNAVAILABLE"
        r = client.post("/api/code/test", headers=auth, json={**test, "language": "python", "environment_version_id": v1["id"]})
        assert r.json()["error"]["code"] == "CODE_ENVIRONMENT_UNAVAILABLE"

        wf = graph(v1["id"])
        saved = client.post("/api/workflows", headers=auth, json=wf).json()["data"]
        assert saved["errors"] == []
        workflow = client.get(f"/api/workflows/{saved['id']}", headers=auth).json()["data"]
        assert workflow["nodes"][1]["data"]["environment_version_id"] == v1["id"]
        with client.websocket_connect("/ws/run?token=" + auth["Authorization"][7:]) as ws:
            ws.send_json({"workflow_id": saved["id"], "input": {"value": "ran"}})
            for _ in range(30):
                event = ws.receive_json()
                if event["type"] == "error":
                    pytest.fail(str(event))
                if event["type"] == "run_finished":
                    break
            else:
                pytest.fail("Workflow did not finish")
        assert used == [image("a"), image("a")]
        assert client.get(f"/api/workflows/{saved['id']}/export/typescript", headers=auth).json()["error"]["code"] == "CODE_ENVIRONMENT_EXPORT_UNAVAILABLE"

        assert P.code_written(wf, graph(v2["id"]))
        monkeypatch.setenv("STUDIO_CODE_RUNTIME", "subprocess")
        r = client.post("/api/code/test", headers=auth, json={**test, "environment_version_id": v1["id"]})
        assert r.json()["error"]["code"] == "CODE_ENVIRONMENT_DISABLED"


def test_expired_build_releases_slot_and_cannot_publish_late():
    repo = CodeEnvironmentRepository(get_db())
    old, retry = uuid4().hex, uuid4().hex
    now = time.time()
    name = f"Expiry {old}"
    assert repo.start(old, name, "python", ["openpyxl==3.1.5"], now - 600)
    try:
        repo.expire_build(now - 390)
        assert repo.get(old).status == "failed"
        assert repo.start(retry, name, "python", ["openpyxl==3.1.5"], now).version == 2
        repo.finish(old, image=image("a"), error=None)
        assert repo.get(old).image is None
    finally:
        repo.finish(retry, image=None, error="Test completed")


@pytest.mark.parametrize(("language", "specs"), [
    ("python", ["numpy>=1.24"]),
    ("python", ["colorama==0.4.6\n--index-url=https://example.org"]),
    ("python", ["python_dateutil==2.9.0", "Python-Dateutil==2.9.1"]),
    ("typescript", ["https://example.org/library.ts"]),
    ("typescript", ["npm:zod@3.25.76", "npm:zod@3.25.75"]),
])
def test_build_specs_reject_ranges_urls_and_duplicate_names(language, specs):
    with pytest.raises(ValueError):
        code_images.validate_packages(language, specs)
