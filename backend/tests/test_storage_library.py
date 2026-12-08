"""Private Storage contracts, including the optional real S3 backend."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import time
from urllib.parse import quote
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select

from app.api import deps
from app.models import StorageFile
from app.models.database import MIGRATIONS_DIR
from app.repositories.teams import TeamRepository
from app.storage.base import StoreError, is_service_key
from app.storage.library import library_store, object_key
from test_datasets import auth, client, error  # noqa: F401
from test_identity_migration import db  # noqa: F401

BASE = "/api/storage/collections"
S3 = {key: os.environ.get(f"STUDIO_TEST_S3_{key}") for key in
      ("ENDPOINT", "BUCKET", "ACCESS_KEY_ID", "SECRET_ACCESS_KEY")}


@pytest.fixture
def storage(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(tmp_path / "library"))
    monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "fs")
    monkeypatch.delenv("STUDIO_STORAGE_S3_BUCKET", raising=False)


def create(client, name="Documents", team_id=None, user="owner"):
    response = client.post(BASE, headers=auth(user), json={"name": name, "team_id": team_id})
    assert response.status_code == 201, response.text
    return f"{BASE}/{response.json()['data']['id']}"


def upload(client, collection, data=b"Name,Total\nAn,12\n", *, name="Báo cáo.csv",
           key=None, user="owner", mime="text/csv"):
    headers = {**auth(user), "X-File-Name": quote(name), "Content-Type": mime}
    if key is not None:
        headers["Idempotency-Key"] = key
    return client.post(collection + "/files", content=data, headers=headers)


def files(client, collection, user="owner", **params):
    response = client.get(collection + "/files", headers=auth(user), params=params)
    assert response.is_success, response.text
    return response.json()["data"]


@pytest.mark.parametrize("backend", ["fs", "s3"])
def test_private_storage_contract(client, storage, db, monkeypatch, backend):
    if backend == "s3":
        if not S3["ENDPOINT"] or not S3["BUCKET"]:
            pytest.skip("set STUDIO_TEST_S3_ENDPOINT and STUDIO_TEST_S3_BUCKET")
        for key, value in S3.items():
            if value is not None:
                monkeypatch.setenv(f"STUDIO_STORAGE_S3_{key}", value)
        monkeypatch.setenv("STUDIO_STORAGE_S3_PREFIX", f"test-{uuid4().hex}")
        monkeypatch.setenv("STUDIO_STORAGE_S3_REGION", "us-east-1")
        monkeypatch.setenv("STUDIO_STORAGE_S3_PATH_STYLE", "1")
        monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "s3")

    personal = create(client)
    team = create(client, team_id="support")
    error(client.get(team), 401, "AUTH_REQUIRED")
    error(client.get(personal, headers=auth("member")), 404, "STORAGE_COLLECTION_NOT_FOUND")
    error(client.get(team, headers=auth("other")), 404, "STORAGE_COLLECTION_NOT_FOUND")
    error(client.post(BASE, headers=auth("other"), json={"name": "Secret", "team_id": "support"}),
          404, "STORAGE_COLLECTION_NOT_FOUND")
    error(client.post(BASE, headers=auth("owner"), json={"name": " documents "}), 409, "STORAGE_NAME_TAKEN")
    error(upload(client, team, user="member"), 403, "PERMISSION_DENIED")
    assert not client.get(team, headers=auth("member")).json()["data"]["can_write"]
    page = client.get(BASE, headers=auth("owner"), params={"limit": 1}).json()["data"]
    assert len(page["items"]) == 1 and page["next_offset"] == 1

    payload = b"<html><script>console.log('safe download')</script>"
    response = upload(client, team, payload, name="Báo cáo.html", key="request-1", mime="text/html")
    assert response.status_code == 201, response.text
    stored = response.json()["data"]
    assert upload(client, team, payload, name=stored["name"], key="request-1", mime="text/html").json()["data"] == stored
    error(upload(client, team, b"different", name=stored["name"], key="request-1", mime="text/html"),
          409, "STORAGE_UPLOAD_KEY_CONFLICT")
    error(upload(client, team, name="../file.txt"), 400, "STORAGE_NAME_INVALID")
    error(upload(client, team, name="bad\nname"), 400, "STORAGE_NAME_INVALID")
    assert files(client, team, "member", q="BÁO CÁO")["items"] == [stored]
    assert files(client, team, q="%")["items"] == []
    assert files(client, team, limit=1)["next_offset"] is None
    usage = client.get(team, headers=auth("member")).json()["data"]["usage"]
    assert (usage["files"], usage["bytes"]) == (1, len(payload))
    file_url = f"{team}/files/{stored['id']}"
    download = file_url + "/download"
    response = client.get(download, headers=auth("member"))
    assert response.content == payload
    assert response.headers["content-disposition"].startswith("attachment;")
    assert quote(stored["name"]) in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "location" not in response.headers
    assert set(stored) == {"id", "name", "size", "content_type", "created"}

    error(client.get(download, headers=auth("other")), 404, "STORAGE_COLLECTION_NOT_FOUND")
    error(client.get(f"{personal}/files/{stored['id']}/download", headers=auth("owner")), 404, "STORAGE_FILE_NOT_FOUND")
    TeamRepository(db).remove_member("support", "member")
    error(client.get(download, headers=auth("member")), 404, "STORAGE_COLLECTION_NOT_FOUND")
    error(client.delete(team, headers=auth("owner")), 409, "STORAGE_COLLECTION_NOT_EMPTY")

    store, _ = library_store(backend)
    assert store.exists(object_key(stored["id"]))
    assert not is_service_key(f"storage-library/{object_key(stored['id'])}")
    assert client.delete(file_url, headers=auth("owner")).json()["data"]["ok"]
    assert not store.exists(object_key(stored["id"]))
    error(client.get(download, headers=auth("owner")), 404, "STORAGE_FILE_NOT_FOUND")
    assert client.delete(team, headers=auth("owner")).json()["data"]["ok"]


def test_pending_upload_reserves_quota_and_remains_private(client, storage, monkeypatch):
    collection = create(client)
    monkeypatch.setenv("STUDIO_STORAGE_MAX_COLLECTION_FILES", "1")
    store, _ = library_store("fs")
    put = store.put
    entered, release = Event(), Event()

    def blocked_put(*args):
        entered.set()
        assert release.wait(10)
        put(*args)

    monkeypatch.setattr(store, "put", blocked_put)
    with ThreadPoolExecutor(max_workers=1) as pool:
        request = pool.submit(upload, client, collection, key="first")
        try:
            assert entered.wait(5)
            assert files(client, collection)["items"] == []
            error(upload(client, collection, key="first"), 409, "STORAGE_UPLOAD_PENDING")
            error(upload(client, collection, key="second"), 409, "STORAGE_QUOTA_EXCEEDED")
            error(client.delete(collection, headers=auth("owner")), 409, "STORAGE_COLLECTION_NOT_EMPTY")
        finally:
            release.set()
        response = request.result(timeout=10)
    assert response.status_code == 201, response.text
    assert files(client, collection)["items"] == [response.json()["data"]]


def test_byte_quota_recovers_after_delete(client, storage, monkeypatch):
    collection = create(client)
    monkeypatch.setenv("STUDIO_STORAGE_MAX_COLLECTION_MB", "1")
    payload = b"x" * (600 * 1024)
    first = upload(client, collection, payload, key="first")
    assert first.status_code == 201, first.text
    error(upload(client, collection, payload, key="second"), 409, "STORAGE_QUOTA_EXCEEDED")
    file_id = first.json()["data"]["id"]
    assert client.delete(f"{collection}/files/{file_id}", headers=auth("owner")).status_code == 200
    assert upload(client, collection, payload, key="second").status_code == 201


def test_failed_publication_and_scoped_cleanup(client, storage, db, monkeypatch):
    collection = create(client, team_id="support")
    store, _ = library_store("fs")
    put = store.put
    delete = store.delete

    def corrupt(key, file, mime):
        put(key, b"wrong", mime)

    def unavailable(key):
        raise StoreError("temporary failure")

    monkeypatch.setattr(store, "put", corrupt)
    monkeypatch.setattr(store, "delete", unavailable)
    response = upload(client, collection, key="retry")
    error(response, 503, "STORAGE_BACKEND_UNAVAILABLE")
    assert files(client, collection)["items"] == []
    with db.session() as session:
        invalid = session.scalar(select(StorageFile))
        assert invalid.status == "deleting"
        assert store.exists(object_key(invalid.id))

    monkeypatch.setattr(store, "put", put)
    monkeypatch.setattr(store, "delete", delete)
    deps.storage_service().sweep()
    assert not store.exists(object_key(invalid.id))
    response = upload(client, collection, key="retry")
    assert response.status_code == 201, response.text
    file_id = response.json()["data"]["id"]

    foreign_key = f"files/{uuid4().hex}"
    store.put(foreign_key, b"retain", "application/octet-stream")
    TeamRepository(db).delete("support")
    error(client.get(collection, headers=auth("owner")), 404, "STORAGE_COLLECTION_NOT_FOUND")
    deps.storage_service().sweep(now=time() + 7200)
    assert not store.exists(object_key(file_id))
    assert store.exists(foreign_key)


def test_interrupted_pending_upload_expires(client, storage, db):
    collection = create(client)
    store, location = library_store("fs")
    file_id = uuid4().hex
    with db.session() as session:
        session.add(StorageFile(id=file_id, collection_id=collection.rsplit("/", 1)[-1], uploaded_by="owner",
                                name="file", name_key="file", content_type="text/plain", size=1, digest="",
                                backend="fs", location=location, status="pending", created=time()-7200))
        session.commit()
    store.put(object_key(file_id), b"1", "text/plain")
    part = store.root / "files" / ".part-interrupted"
    part.write_bytes(b"partial")
    os.utime(part, (time() - 7200, time() - 7200))
    assert files(client, collection)["items"] == []
    deps.storage_service().sweep()
    assert not store.exists(object_key(file_id))
    assert not part.exists()
    with db.session() as session:
        assert session.get(StorageFile, file_id) is None


def test_upload_stream_limit_and_disable_flag(client, storage, monkeypatch):
    collection = create(client)
    monkeypatch.setenv("STUDIO_STORAGE_MAX_FILE_MB", "1")
    chunks = iter([b"." * (1024 * 1024), b"."])
    response = upload(client, collection, chunks)
    error(response, 413, "PAYLOAD_TOO_LARGE")
    assert files(client, collection)["items"] == []

    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "0")
    error(client.get(collection, headers=auth("owner")), 404, "STORAGE_DISABLED")
    assert client.get("/api/health").json()["data"]["storage_enabled"] is False


def test_storage_migration_is_additive_and_guards_existing_collections(client, storage, db):
    collection = create(client)
    cfg = Config()
    cfg.set_main_option("script_location", MIGRATIONS_DIR)

    def downgrade():
        with db.engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "0076_code_environments")

    with pytest.raises(RuntimeError, match="Remove empty Storage collections"):
        downgrade()
    assert client.get(collection, headers=auth("owner")).status_code == 200
    assert client.delete(collection, headers=auth("owner")).status_code == 200
    downgrade()
    assert "storage_files" not in inspect(db.engine).get_table_names()
    assert "code_environments" in inspect(db.engine).get_table_names()
    db.migrate()
    assert "storage_files" in inspect(db.engine).get_table_names()
