"""Sample read-only private Storage seeding and access rules in demo mode."""

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core import config, security
from app.core.errors import AppError
from app.main import create_app
from app.models.database import Database
from app.services import demo_service, demo_storage, seed
from app.storage import library


def _data(response, status=200):
    assert response.status_code == status, response.text
    return response.json()["data"]


def _auth(uid, email):
    return {"Authorization": f"Bearer {security.make_token(uid, email)}"}


def test_storage_enabled_defaults_in_and_out_of_demo_mode(monkeypatch):
    monkeypatch.delenv("STUDIO_DEMO_MODE", raising=False)
    monkeypatch.delenv("STUDIO_ENABLE_STORAGE", raising=False)
    assert config.storage_enabled() is True

    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    assert config.storage_enabled() is True

    for disabled in ("0", "false", "no", "off"):
        monkeypatch.setenv("STUDIO_ENABLE_STORAGE", disabled)
        assert config.storage_enabled() is False

    monkeypatch.delenv("STUDIO_ENABLE_STORAGE", raising=False)
    monkeypatch.setenv("STUDIO_DEMO_MODE", "true")
    assert config.storage_enabled() is True

    for disabled in ("0", "false", "no", "off"):
        monkeypatch.setenv("STUDIO_ENABLE_STORAGE", disabled)
        assert config.storage_enabled() is False


def test_demo_storage_is_readable_but_immutable_for_old_and_new_visitors(tmp_path, monkeypatch):
    library._build.cache_clear()
    db = Database(f"sqlite:///{tmp_path}/demo-storage.db")
    monkeypatch.setattr(deps, "get_db", lambda: db)
    monkeypatch.setattr("app.main.get_db", lambda: db)
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(tmp_path / "storage-fs"))
    monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "fs")
    monkeypatch.delenv("STUDIO_STORAGE_S3_BUCKET", raising=False)

    monkeypatch.setenv("STUDIO_DEMO_MODE", "false")
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    seed.bootstrap(db)
    admin = _auth("admin", config.DEMO_EMAIL)
    sample_path = f"/api/storage/collections/{demo_storage.COLLECTION_ID}"

    with TestClient(create_app(), base_url="https://testserver") as studio:
        assert _data(studio.get("/api/storage/collections", headers=admin))["items"] == []
        private = _data(studio.post("/api/storage/collections", headers=admin, json={"name": "Private"}), 201)

    old_visitor = demo_service.start_visit(db)

    monkeypatch.delenv("STUDIO_ENABLE_STORAGE", raising=False)
    monkeypatch.setenv("STUDIO_DEMO_MODE", "true")
    with TestClient(create_app(), base_url="https://testserver") as client:
        assert _data(client.get("/api/health"))["storage_enabled"] is True

        # Repeated bootstrap stays idempotent and creates the 4 sample files once.
        seed.bootstrap(db)
        collection = _data(client.get(sample_path, headers=admin))
        assert collection["name"] == demo_storage.COLLECTION_NAME
        assert collection["usage"]["files"] == len(demo_storage.SAMPLE_FILES)

        for visitor in (_auth(old_visitor, "visitor@example.org"), None):
            if visitor is None:
                login = _data(client.post("/api/auth/login", json=demo_service.options()))
                assert login["user"]["role"] == "viewer"
                visitor = {"Authorization": f"Bearer {login['token']}"}

            catalog = _data(client.get("/api/storage/collections", headers=visitor))
            assert catalog["can_create"] is False
            assert [item["id"] for item in catalog["items"]] == [demo_storage.COLLECTION_ID]

            detail = _data(client.get(sample_path, headers=visitor))
            assert detail["can_write"] is False
            assert detail["usage"]["files"] == len(demo_storage.SAMPLE_FILES)

            listed = _data(client.get(f"{sample_path}/files", headers=visitor))
            by_name = {item["name"]: item for item in listed["items"]}
            assert set(by_name) == {name for _, name, _, _ in demo_storage.SAMPLE_FILES}

            filtered = _data(client.get(f"{sample_path}/files", headers=visitor, params={"q": "monthly-metrics"}))
            assert [item["name"] for item in filtered["items"]] == ["monthly-metrics.csv"]

            for _, name, content_type, payload in demo_storage.SAMPLE_FILES:
                file_id = by_name[name]["id"]
                meta = _data(client.get(f"{sample_path}/files/{file_id}", headers=visitor))
                assert meta["content_type"] == content_type
                assert meta["size"] == len(payload)
                downloaded = client.get(f"{sample_path}/files/{file_id}/download", headers=visitor)
                assert downloaded.status_code == 200
                assert downloaded.content == payload

            hidden = client.get(f"/api/storage/collections/{private['id']}", headers=visitor)
            assert hidden.status_code == 404 and hidden.json()["error"]["code"] == "STORAGE_COLLECTION_NOT_FOUND"

            target_file_id = by_name["monthly-metrics.csv"]["id"]
            for method, endpoint, kwargs in (
                ("POST", "/api/storage/collections", {"json": {"name": "Blocked"}}),
                (
                    "POST",
                    f"{sample_path}/files",
                    {"content": b"x", "headers": {"X-File-Name": "note.txt", "Content-Type": "text/plain"}},
                ),
                ("DELETE", f"{sample_path}/files/{target_file_id}", {}),
                ("DELETE", sample_path, {}),
                ("PUT", f"{sample_path}/access/grants/example", {}),
            ):
                headers = {**visitor, **kwargs.pop("headers", {})}
                response = client.request(method, endpoint, headers=headers, **kwargs)
                assert response.status_code == 403 and response.json()["error"]["code"] == "DEMO_READ_ONLY"

        with pytest.raises(AppError) as error:
            deps.storage_runtime_service().read(
                actor=old_visitor,
                workflow_id="example",
                source="ui",
                demo=True,
                binding={"collection_id": demo_storage.COLLECTION_ID, "source": "file", "file_id": target_file_id},
                file_id=target_file_id,
            )
        assert error.value.code == "STORAGE_TRIGGER_UNAVAILABLE"


def test_demo_storage_skipped_when_explicitly_disabled(tmp_path, monkeypatch):
    library._build.cache_clear()
    db = Database(f"sqlite:///{tmp_path}/demo-storage-off.db")
    monkeypatch.setattr(deps, "get_db", lambda: db)
    monkeypatch.setattr("app.main.get_db", lambda: db)
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(tmp_path / "storage-fs"))
    monkeypatch.setenv("STUDIO_DEMO_MODE", "true")
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "0")
    seed.bootstrap(db)

    with TestClient(create_app(), base_url="https://testserver") as client:
        assert _data(client.get("/api/health"))["storage_enabled"] is False
        response = client.get("/api/storage/collections", headers=_auth("admin", config.DEMO_EMAIL))
        assert response.status_code == 404 and response.json()["error"]["code"] == "STORAGE_DISABLED"
