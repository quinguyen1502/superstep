"""Storage public share links: management, anonymous reads, security headers, and cascade cleanup."""
from urllib.parse import quote

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select

from app.api import deps
from app.models import AuditEvent, StorageCollection, StorageFile, StorageShare, User
from app.models.database import MIGRATIONS_DIR
from app.repositories.teams import TeamRepository
from app.services import demo_service
from app.services.pat_service import digest
from app.services.rate_limit import InMemoryRateLimiter
from test_datasets import auth, client, error  # noqa: F401
from test_identity_migration import db  # noqa: F401

BASE = "/api/storage/collections"
PUBLIC = "/api/public/v1/storage-view"
SECRET = "X-Storage-Share"


@pytest.fixture
def storage(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")
    monkeypatch.setenv("STUDIO_STORAGE_FS_PATH", str(tmp_path / "library"))
    monkeypatch.setenv("STUDIO_STORAGE_BACKEND", "fs")
    monkeypatch.delenv("STUDIO_STORAGE_S3_BUCKET", raising=False)


@pytest.fixture(autouse=True)
def share_limiter(monkeypatch):
    limiter = InMemoryRateLimiter()
    monkeypatch.setattr(deps, "get_rate_limiter", lambda: limiter)


def create_collection(client, name="Documents", team_id=None, user="owner"):
    response = client.post(BASE, headers=auth(user), json={"name": name, "team_id": team_id})
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def upload_file(client, collection_id, payload=b"hello\n", *, name="notes.txt", mime="text/plain", user="owner"):
    response = client.post(
        f"{BASE}/{collection_id}/files",
        content=payload,
        headers={**auth(user), "X-File-Name": quote(name), "Content-Type": mime},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def issue_share(client, collection_id, *, user="owner", **body):
    response = client.post(f"{BASE}/{collection_id}/shares", headers=auth(user), json=body)
    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()["data"]


def public_get(client, secret=None, path="", **query):
    headers = {SECRET: secret} if secret is not None else {}
    response = client.get(PUBLIC + path, params=query, headers=headers)
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-robots-tag"] == "noindex"
    assert response.headers["referrer-policy"] == "no-referrer"
    return response


def test_storage_share_collection_and_single_file_lifecycle(client, storage, db):
    collection_id = create_collection(client, "Shared Docs", team_id="support")
    first = upload_file(client, collection_id, b"alpha content\n", name="alpha.txt", mime="text/plain")
    second = upload_file(client, collection_id, b"<svg><script>alert(1)</script></svg>", name="diagram.svg", mime="image/svg+xml")

    # Viewer/outsider cannot list or create shares
    error(client.get(f"{BASE}/{collection_id}/shares", headers=auth("member")), 403, "PERMISSION_DENIED")
    error(client.post(f"{BASE}/{collection_id}/shares", headers=auth("member"), json={"name": "Viewer"}), 403, "PERMISSION_DENIED")
    error(client.get(f"{BASE}/{collection_id}/shares", headers=auth("other")), 404, "STORAGE_COLLECTION_NOT_FOUND")
    error(client.post(f"{BASE}/{collection_id}/shares", headers=auth("owner"), json={"name": "   "}), 400, "STORAGE_NAME_INVALID")
    error(
        client.post(f"{BASE}/{collection_id}/shares", headers=auth("owner"), json={"name": "Missing", "file_id": "missing-id"}),
        404,
        "STORAGE_FILE_NOT_FOUND",
    )

    collection_share = issue_share(client, collection_id, name="Team Read Only")
    token = collection_share["token"]
    assert token.startswith("stsh_")
    assert collection_share["scope"] == "collection"
    assert collection_share["file_id"] is None
    assert collection_share["available"] is True

    # Raw token is hashed at rest and never returned in list responses
    listed = client.get(f"{BASE}/{collection_id}/shares", headers=auth("owner"))
    assert listed.status_code == 200
    assert listed.headers["cache-control"] == "no-store"
    items = listed.json()["data"]["items"]
    assert len(items) == 1
    assert "token" not in items[0]
    assert "token_hash" not in items[0]
    with db.session() as session:
        stored = session.get(StorageShare, collection_share["id"])
        assert stored is not None
        assert stored.token_hash == digest(token)

    # Public metadata omits internal IDs/owners and rejects unexpected query params
    meta = public_get(client, token)
    assert meta.status_code == 200, meta.text
    assert meta.json()["data"] == {"name": "Team Read Only", "scope": "collection", "expires_at": None, "file": None}
    error(public_get(client, token, extra="1"), 400, "BAD_REQUEST")

    # Collection files listing supports search and pagination
    all_files = public_get(client, token, "/files", limit=1, offset=0)
    assert all_files.status_code == 200
    assert len(all_files.json()["data"]["items"]) == 1
    assert all_files.json()["data"]["next_offset"] == 1
    filtered = public_get(client, token, "/files", q="alpha")
    assert [row["id"] for row in filtered.json()["data"]["items"]] == [first["id"]]
    # Collection share cannot call single-file /download directly
    error(public_get(client, token, "/download"), 404, "STORAGE_SHARE_NOT_FOUND")

    # Download inside collection share forces XSS-safe attachment headers
    downloaded = public_get(client, token, f"/files/{second['id']}/download")
    assert downloaded.status_code == 200
    assert downloaded.content == b"<svg><script>alert(1)</script></svg>"
    assert downloaded.headers["content-disposition"].startswith('attachment; filename="diagram.svg"')
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    assert downloaded.headers["content-security-policy"] == "sandbox"

    # Single-file share restricts access exclusively to that file
    file_share = issue_share(client, collection_id, name="Only Alpha", file_id=first["id"], expires_in_hours=24)
    file_token = file_share["token"]
    assert file_share["scope"] == "file"
    assert file_share["file_name"] == "alpha.txt"
    file_meta = public_get(client, file_token)
    assert file_meta.status_code == 200
    assert file_meta.json()["data"]["scope"] == "file"
    assert file_meta.json()["data"]["file"]["id"] == first["id"]
    assert file_meta.json()["data"]["expires_at"] is not None

    error(public_get(client, file_token, "/files"), 404, "STORAGE_SHARE_NOT_FOUND")
    error(public_get(client, file_token, f"/files/{second['id']}/download"), 404, "STORAGE_SHARE_NOT_FOUND")
    single_dl = public_get(client, file_token, "/download")
    assert single_dl.status_code == 200
    assert single_dl.content == b"alpha content\n"

    # Rotate replaces secret immediately; old token yields uniform 404
    rotated = client.post(f"{BASE}/{collection_id}/shares/{collection_share['id']}/rotate", headers=auth("owner"))
    assert rotated.status_code == 200
    new_token = rotated.json()["data"]["token"]
    assert new_token != token
    error(public_get(client, token), 404, "STORAGE_SHARE_NOT_FOUND")
    assert public_get(client, new_token).status_code == 200

    # Revoke disables token immediately and logs audit trail
    revoked = client.delete(f"{BASE}/{collection_id}/shares/{collection_share['id']}", headers=auth("owner"))
    assert revoked.status_code == 200
    error(public_get(client, new_token), 404, "STORAGE_SHARE_NOT_FOUND")

    with db.session() as session:
        actions = list(
            session.scalars(
                select(AuditEvent.action)
                .where(AuditEvent.target_id == collection_share["id"])
                .order_by(AuditEvent.ts)
            )
        )
        assert actions == ["share.storage_create", "share.storage_rotate", "share.storage_revoke"]


def test_storage_share_security_expiry_and_cascade(client, storage, db, monkeypatch):
    collection_id = create_collection(client, "Secure Box")
    target = upload_file(client, collection_id, b"secret\n", name="secret.txt")
    share = issue_share(client, collection_id, name="Expiring", file_id=target["id"], expires_in_hours=1)
    token = share["token"]

    # Malformed, missing, and duplicate headers return uniform 404
    error(public_get(client, None), 404, "STORAGE_SHARE_NOT_FOUND")
    error(public_get(client, "bad-token"), 404, "STORAGE_SHARE_NOT_FOUND")
    error(public_get(client, "stsh_" + ("A" * 43)), 404, "STORAGE_SHARE_NOT_FOUND")
    dup = client.get(PUBLIC, headers=[(SECRET, token), (SECRET, token)])
    assert dup.status_code == 404 and dup.json()["error"]["code"] == "STORAGE_SHARE_NOT_FOUND"

    # Storage disabled returns uniform 404
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "0")
    error(public_get(client, token), 404, "STORAGE_SHARE_NOT_FOUND")
    monkeypatch.setenv("STUDIO_ENABLE_STORAGE", "1")

    # Expiry hides public reads and prevents rotation while showing expired status in management
    with db.session() as session:
        row = session.get(StorageShare, share["id"])
        row.expires_at = row.created - 10
        session.commit()
    error(public_get(client, token), 404, "STORAGE_SHARE_NOT_FOUND")
    error(client.post(f"{BASE}/{collection_id}/shares/{share['id']}/rotate", headers=auth("owner")), 404, "STORAGE_SHARE_NOT_FOUND")
    listed = client.get(f"{BASE}/{collection_id}/shares", headers=auth("owner")).json()["data"]["items"]
    assert listed[0]["expired"] is True and listed[0]["available"] is False

    # Deleting the target file cascades its single-file shares and renders their tokens unavailable
    fresh = issue_share(client, collection_id, name="File Link", file_id=target["id"])
    assert client.delete(f"{BASE}/{collection_id}/files/{target['id']}", headers=auth("owner")).status_code == 200
    error(public_get(client, fresh["token"]), 404, "STORAGE_SHARE_NOT_FOUND")
    error(public_get(client, token), 404, "STORAGE_SHARE_NOT_FOUND")
    assert client.get(f"{BASE}/{collection_id}/shares", headers=auth("owner")).json()["data"]["items"] == []

    # Collection share + team delete cascade cleanly on SQLite
    team_col = create_collection(client, "Team Cascade", team_id="support")
    _team_share = issue_share(client, team_col, name="Team Link")
    TeamRepository(db).delete("support")
    with db.session() as session:
        assert session.scalar(select(StorageShare).where(StorageShare.collection_id == team_col)) is None
        assert session.get(StorageCollection, team_col) is None


def test_storage_share_rate_limits_and_demo_guard(client, storage, db, monkeypatch):
    collection_id = create_collection(client, "Rate Checked")
    _file = upload_file(client, collection_id, b"data\n", name="data.txt")
    share = issue_share(client, collection_id, name="Rate Link")
    token = share["token"]

    monkeypatch.setenv("STUDIO_PUBLIC_STORAGE_RATE_IP", "2")
    monkeypatch.setenv("STUDIO_PUBLIC_STORAGE_RATE_LINK", "10")
    assert public_get(client, token).status_code == 200
    assert public_get(client, token).status_code == 200
    limited = public_get(client, token)
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert int(limited.headers["retry-after"]) >= 1

    # Demo visitor writes on share management endpoints are blocked
    with db.session() as session:
        session.add(User(id=demo_service.VISITOR_ID, email=demo_service.VISITOR_EMAIL, role="viewer"))
        session.commit()
    assert demo_service.refuses("POST", f"{BASE}/{collection_id}/shares", demo_service.VISITOR_ID)
    assert demo_service.refuses("DELETE", f"{BASE}/{collection_id}/shares/{share['id']}", demo_service.VISITOR_ID)
    assert not demo_service.refuses("GET", PUBLIC, None)


def test_storage_shares_migration_roundtrip(db):
    config = Config()
    config.set_main_option("script_location", MIGRATIONS_DIR)
    config.set_main_option("sqlalchemy.url", db.url)

    command.upgrade(config, "0080_storage_grant_permissions")
    assert "storage_shares" not in inspect(db.engine).get_table_names()

    command.upgrade(config, "0081_storage_shares")
    inspector = inspect(db.engine)
    assert "storage_shares" in inspector.get_table_names()
    columns = {col["name"] for col in inspector.get_columns("storage_shares")}
    assert {"id", "collection_id", "file_id", "name", "token_hash", "expires_at", "created", "updated", "revoked"} <= columns

    command.downgrade(config, "0080_storage_grant_permissions")
    assert "storage_shares" not in inspect(db.engine).get_table_names()
    command.upgrade(config, "head")
