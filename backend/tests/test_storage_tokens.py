"""Scoped Storage API tokens, public v1 collection endpoints, and SQLite cascade cleanup."""
from urllib.parse import quote

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select

from app.models import AuditEvent, StorageApiToken, StorageCollection, User
from app.models.database import MIGRATIONS_DIR
from app.repositories.teams import TeamRepository
from app.repositories.user_data import UserDataRepository
from app.services import demo_service
from app.services.pat_service import digest
from test_datasets import auth, client, error  # noqa: F401
from test_identity_migration import db  # noqa: F401

BASE = "/api/storage/collections"
PUBLIC = "/api/v1/storage/collections"


@pytest.fixture
def storage(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(tmp_path / "library"))
    monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "fs")
    monkeypatch.delenv("STUDIO_STORAGE_S3_BUCKET", raising=False)


def create_collection(client, name="API Box", team_id=None, user="owner"):
    response = client.post(BASE, headers=auth(user), json={"name": name, "team_id": team_id})
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def issue_token(client, collection_id, *, name="CLI", permission="read", allow_delete=False, user="owner"):
    response = client.post(
        f"{BASE}/{collection_id}/tokens",
        headers=auth(user),
        json={"name": name, "permission": permission, "allow_delete": allow_delete},
    )
    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()["data"]


def bearer(secret):
    return {"Authorization": f"Bearer {secret}"}


def test_storage_api_token_lifecycle_and_scope_matrix(client, storage, db):
    cid = create_collection(client, "Service Files", team_id="support")
    other_cid = create_collection(client, "Other Box")

    # Viewer and outsider cannot manage tokens
    error(client.get(f"{BASE}/{cid}/tokens", headers=auth("member")), 403, "PERMISSION_DENIED")
    error(client.post(f"{BASE}/{cid}/tokens", headers=auth("member"), json={"name": "Bad"}), 403, "PERMISSION_DENIED")
    error(client.get(f"{BASE}/{cid}/tokens", headers=auth("other")), 404, "STORAGE_COLLECTION_NOT_FOUND")
    error(client.post(f"{BASE}/{cid}/tokens", headers=auth("owner"), json={"name": "   "}), 400, "STORAGE_NAME_INVALID")

    read_tok = issue_token(client, cid, name="Reader", permission="read", allow_delete=False)
    write_tok = issue_token(client, cid, name="Writer", permission="write", allow_delete=False)
    rw_tok = issue_token(client, cid, name="RW Delete", permission="read_write", allow_delete=True)
    assert read_tok["token"].startswith("sttok_")

    # Tokens are stored hashed and omitted on list
    listed = client.get(f"{BASE}/{cid}/tokens", headers=auth("owner"))
    assert listed.status_code == 200
    assert listed.headers["cache-control"] == "no-store"
    items = listed.json()["data"]["items"]
    assert len(items) == 3
    assert all("token" not in item and "token_hash" not in item for item in items)
    with db.session() as session:
        stored = session.get(StorageApiToken, read_tok["id"])
        assert stored is not None and stored.token_hash == digest(read_tok["token"])

    # Missing/invalid/cross-collection tokens rejected on v1 API
    v1_files = f"{PUBLIC}/{cid}/files"
    error(client.get(v1_files), 401, "AUTH_REQUIRED")
    error(client.get(v1_files, headers=bearer("bad_tok")), 401, "AUTH_TOKEN_INVALID")
    error(client.get(f"{PUBLIC}/{other_cid}/files", headers=bearer(rw_tok["token"])), 401, "AUTH_TOKEN_INVALID")

    # Write-only uploads (including idempotency replay), cannot read/list/download/delete
    up_headers = {
        **bearer(write_tok["token"]),
        "X-File-Name": quote("Báo cáo.txt"),
        "Idempotency-Key": "sync-1",
        "Content-Type": "text/plain",
    }
    uploaded = client.post(v1_files, content=b"first\n", headers=up_headers)
    assert uploaded.status_code == 201, uploaded.text
    file_id = uploaded.json()["data"]["id"]
    assert client.post(v1_files, content=b"first\n", headers=up_headers).json()["data"]["id"] == file_id
    error(client.post(v1_files, content=b"changed", headers=up_headers), 409, "STORAGE_UPLOAD_KEY_CONFLICT")
    error(client.get(v1_files, headers=bearer(write_tok["token"])), 403, "STORAGE_TOKEN_SCOPE")
    error(client.get(f"{v1_files}/{file_id}", headers=bearer(write_tok["token"])), 403, "STORAGE_TOKEN_SCOPE")
    error(client.get(f"{v1_files}/{file_id}/download", headers=bearer(write_tok["token"])), 403, "STORAGE_TOKEN_SCOPE")
    error(client.delete(f"{v1_files}/{file_id}", headers=bearer(write_tok["token"])), 403, "STORAGE_TOKEN_SCOPE")

    # Read-only lists, searches, reads metadata & downloads, cannot upload or delete
    files_page = client.get(v1_files, params={"q": "báo"}, headers=bearer(read_tok["token"]))
    assert files_page.status_code == 200 and [f["id"] for f in files_page.json()["data"]["items"]] == [file_id]
    meta = client.get(f"{v1_files}/{file_id}", headers=bearer(read_tok["token"]))
    assert meta.status_code == 200 and meta.json()["data"]["name"] == "Báo cáo.txt"
    dl = client.get(f"{v1_files}/{file_id}/download", headers=bearer(read_tok["token"]))
    assert dl.status_code == 200 and dl.content == b"first\n"
    assert dl.headers["content-disposition"].startswith('attachment; filename="Bo co.txt"')
    assert dl.headers["x-content-type-options"] == "nosniff"
    error(client.post(v1_files, content=b"x", headers={**bearer(read_tok["token"]), "X-File-Name": "x.txt"}), 403, "STORAGE_TOKEN_SCOPE")
    error(client.delete(f"{v1_files}/{file_id}", headers=bearer(read_tok["token"])), 403, "STORAGE_TOKEN_SCOPE")

    # Rotate read token -> old secret stops immediately, new works
    rotated = client.post(f"{BASE}/{cid}/tokens/{read_tok['id']}/rotate", headers=auth("owner"))
    assert rotated.status_code == 200 and rotated.headers["cache-control"] == "no-store"
    new_read_secret = rotated.json()["data"]["token"]
    assert new_read_secret != read_tok["token"]
    error(client.get(v1_files, headers=bearer(read_tok["token"])), 401, "AUTH_TOKEN_INVALID")
    assert client.get(v1_files, headers=bearer(new_read_secret)).status_code == 200

    # read_write + allow_delete deletes file
    deleted = client.delete(f"{v1_files}/{file_id}", headers=bearer(rw_tok["token"]))
    assert deleted.status_code == 200 and deleted.json()["data"] == {"ok": True, "id": file_id}
    error(client.get(f"{v1_files}/{file_id}", headers=bearer(new_read_secret)), 404, "STORAGE_FILE_NOT_FOUND")

    # Revoke disables token immediately and logs audit trail
    revoked = client.delete(f"{BASE}/{cid}/tokens/{read_tok['id']}", headers=auth("owner"))
    assert revoked.status_code == 200
    error(client.get(v1_files, headers=bearer(new_read_secret)), 401, "AUTH_TOKEN_INVALID")
    error(client.delete(f"{BASE}/{cid}/tokens/{read_tok['id']}", headers=auth("owner")), 404, "STORAGE_TOKEN_NOT_FOUND")

    with db.session() as session:
        actions = list(
            session.scalars(
                select(AuditEvent.action)
                .where(AuditEvent.target_id == cid, AuditEvent.action.like("storage.token_%"))
                .order_by(AuditEvent.ts)
            )
        )
        assert actions[:3] == ["storage.token_issue"] * 3
        assert "storage.token_rotate" in actions and "storage.token_revoke" in actions


def test_storage_token_security_disable_issuer_loss_and_cascade(client, storage, db, monkeypatch):
    cid = create_collection(client, "Cascade Box")
    tok = issue_token(client, cid, name="App", permission="read_write", allow_delete=True)
    secret = tok["token"]

    # Disabled storage blocks v1 endpoint cleanly
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "0")
    error(client.get(f"{PUBLIC}/{cid}/files", headers=bearer(secret)), 404, "STORAGE_DISABLED")
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")

    # Demo guard blocks visitor writes on token management endpoints
    with db.session() as session:
        session.add(User(id=demo_service.VISITOR_ID, email=demo_service.VISITOR_EMAIL, role="viewer"))
        session.commit()
    assert demo_service.refuses("POST", f"{BASE}/{cid}/tokens", demo_service.VISITOR_ID)
    assert demo_service.refuses("DELETE", f"{BASE}/{cid}/tokens/{tok['id']}", demo_service.VISITOR_ID)

    # Team/collection delete and UserData purge clean up StorageApiToken cleanly on SQLite
    team_cid = create_collection(client, "Team Box", team_id="support")
    _team_tok = issue_token(client, team_cid, name="Team Tok")
    TeamRepository(db).delete("support")
    with db.session() as session:
        assert session.scalar(select(StorageApiToken).where(StorageApiToken.collection_id == team_cid)) is None
        assert session.get(StorageCollection, team_cid) is None

    UserDataRepository(db).purge("owner", runs=True)
    with db.session() as session:
        assert session.scalar(select(StorageApiToken).where(StorageApiToken.issuer_id == "owner")) is None


def test_storage_api_tokens_migration_roundtrip(db):
    config = Config()
    config.set_main_option("script_location", MIGRATIONS_DIR)
    config.set_main_option("sqlalchemy.url", db.url)

    command.upgrade(config, "0081_storage_shares")
    assert "storage_api_tokens" not in inspect(db.engine).get_table_names()

    command.upgrade(config, "0082_storage_api_tokens")
    inspector = inspect(db.engine)
    assert "storage_api_tokens" in inspector.get_table_names()
    columns = {col["name"] for col in inspector.get_columns("storage_api_tokens")}
    assert {
        "id", "collection_id", "issuer_id", "name", "permission", "allow_delete", "token_hash", "prefix", "created", "revoked",
    } <= columns

    command.downgrade(config, "0081_storage_shares")
    assert "storage_api_tokens" not in inspect(db.engine).get_table_names()
    command.upgrade(config, "head")
