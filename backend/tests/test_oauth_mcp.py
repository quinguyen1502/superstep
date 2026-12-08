"""OAuth 2.1 metadata, DCR, PKCE, token rotation/revocation, purge, demo guard, and 0079 migration."""
from __future__ import annotations

import os
import tempfile

os.environ.setdefault("STUDIO_DB", tempfile.mktemp(suffix=".db"))

import base64
from hashlib import sha256
import time
from urllib.parse import parse_qs, urlparse
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect

from app.api.deps import get_db
from app.main import app
from app.models.database import Database, MIGRATIONS_DIR
from app.repositories import OAuthRepository, UserDataRepository
from app.services import demo_service

client = TestClient(app)


def _pkce(verifier: str) -> str:
    return base64.urlsafe_b64encode(sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def _register_user(prefix: str = "oauth") -> tuple[str, dict[str, str], str]:
    res = client.post("/api/auth/register", json={"email": f"{prefix}-{uuid.uuid4().hex[:8]}@example.com", "password": "secret12"})
    assert res.status_code == 200
    tok = res.json()["data"]["token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    uid = client.get("/api/me", headers=hdr).json()["data"]["id"]
    return tok, hdr, uid


def _register_client(redirect_uri: str = "http://127.0.0.1:43210/callback", name: str = "ChatGPT Test", **extra) -> dict:
    payload = {"client_name": name, "redirect_uris": [redirect_uri], **extra}
    res = client.post("/api/oauth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def test_oauth_discovery_metadata_endpoints():
    prm_root = client.get("/.well-known/oauth-protected-resource")
    prm_mcp = client.get("/.well-known/oauth-protected-resource/mcp/studio")
    asm = client.get("/.well-known/oauth-authorization-server")
    assert prm_root.status_code == 200 and prm_mcp.status_code == 200 and asm.status_code == 200

    prm_body = prm_mcp.json()
    assert prm_body["resource"].endswith("/mcp/studio")
    assert prm_body["scopes_supported"] == ["studio:read", "studio:write"]
    assert prm_body["bearer_methods_supported"] == ["header"]

    asm_body = asm.json()
    assert asm_body["authorization_endpoint"].endswith("/oauth/authorize")
    assert asm_body["token_endpoint"].endswith("/api/oauth/token")
    assert asm_body["registration_endpoint"].endswith("/api/oauth/register")
    assert asm_body["revocation_endpoint"].endswith("/api/oauth/revoke")
    assert asm_body["code_challenge_methods_supported"] == ["S256"]


def test_dynamic_client_registration_and_redirect_validation():
    bad = client.post("/api/oauth/register", json={"client_name": "Evil", "redirect_uris": ["http://evil.example.com/cb"]})
    assert bad.status_code == 400 and bad.json()["error"] == "invalid_redirect_uri"

    frag = client.post("/api/oauth/register", json={"client_name": "Frag", "redirect_uris": ["https://app.example.com/cb#sec"]})
    assert frag.status_code == 400 and frag.json()["error"] == "invalid_redirect_uri"

    pub = _register_client("https://chatgpt.com/connector/oauth_callback", token_endpoint_auth_method="none")
    assert pub["client_id"].startswith("oac_")
    assert "client_secret" not in pub


def test_full_pkce_authorization_refresh_rotation_and_revocation():
    _tok, hdr, _uid = _register_user("pkce")
    reg = _register_client("http://127.0.0.1:49999/cb", name="Claude Connector", token_endpoint_auth_method="client_secret_post")
    verifier = "v_" + "x" * 50
    challenge = _pkce(verifier)
    resource = "http://testserver/mcp/studio"

    info = client.get(
        "/api/oauth/authorize/info",
        params={
            "client_id": reg["client_id"],
            "redirect_uri": "http://127.0.0.1:49999/cb",
            "response_type": "code",
            "scope": "studio:read studio:write",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st-123",
            "resource": resource,
        },
        headers=hdr,
    )
    assert info.status_code == 200
    assert info.json()["data"]["client_name"] == "Claude Connector"

    # Deny path returns access_denied without issuing code.
    deny = client.post(
        "/api/oauth/authorize/decision",
        json={
            "decision": "deny",
            "client_id": reg["client_id"],
            "redirect_uri": "http://127.0.0.1:49999/cb",
            "response_type": "code",
            "scope": "studio:read",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st-deny",
        },
        headers=hdr,
    )
    assert deny.status_code == 200
    deny_qs = parse_qs(urlparse(deny.json()["data"]["redirect_to"]).query)
    assert deny_qs["error"] == ["access_denied"] and deny_qs["state"] == ["st-deny"]

    # Approve path issues single-use authorization code; wrong verifier consumes that attempt cleanly.
    approve = client.post(
        "/api/oauth/authorize/decision",
        json={
            "decision": "approve",
            "client_id": reg["client_id"],
            "redirect_uri": "http://127.0.0.1:49999/cb",
            "response_type": "code",
            "scope": "studio:read studio:write",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st-123",
            "resource": resource,
        },
        headers=hdr,
    )
    assert approve.status_code == 200
    bad_code = parse_qs(urlparse(approve.json()["data"]["redirect_to"]).query)["code"][0]

    # Wrong verifier must fail and burn the code.
    bad_tok = client.post(
        "/api/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": bad_code,
            "redirect_uri": "http://127.0.0.1:49999/cb",
            "client_id": reg["client_id"],
            "client_secret": reg["client_secret"],
            "code_verifier": "wrong_verifier_" + "0" * 40,
            "resource": resource,
        },
    )
    assert bad_tok.status_code == 400 and bad_tok.json()["error"] == "invalid_grant"

    # Issue a fresh code for valid exchange.
    approve2 = client.post(
        "/api/oauth/authorize/decision",
        json={
            "decision": "approve",
            "client_id": reg["client_id"],
            "redirect_uri": "http://127.0.0.1:49999/cb",
            "response_type": "code",
            "scope": "studio:read studio:write",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st-123",
            "resource": resource,
        },
        headers=hdr,
    )
    assert approve2.status_code == 200
    code = parse_qs(urlparse(approve2.json()["data"]["redirect_to"]).query)["code"][0]

    # Valid exchange works once.
    tok_res = client.post(
        "/api/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "http://127.0.0.1:49999/cb",
            "client_id": reg["client_id"],
            "client_secret": reg["client_secret"],
            "code_verifier": verifier,
            "resource": resource,
        },
    )
    assert tok_res.status_code == 200, tok_res.text
    tok = tok_res.json()
    assert tok["access_token"].startswith("oat_") and tok["refresh_token"].startswith("ort_")
    assert tok["scope"] == "studio:read studio:write"

    # Code replay must fail.
    replay_code = client.post(
        "/api/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "http://127.0.0.1:49999/cb",
            "client_id": reg["client_id"],
            "client_secret": reg["client_secret"],
            "code_verifier": verifier,
            "resource": resource,
        },
    )
    assert replay_code.status_code == 400

    # Refresh rotates access and refresh tokens.
    ref_res = client.post(
        "/api/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": tok["refresh_token"],
            "client_id": reg["client_id"],
            "client_secret": reg["client_secret"],
        },
    )
    assert ref_res.status_code == 200
    ref = ref_res.json()
    assert ref["access_token"] != tok["access_token"] and ref["refresh_token"] != tok["refresh_token"]

    # Reusing already rotated refresh token revokes the entire token family.
    replay_ref = client.post(
        "/api/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": tok["refresh_token"],
            "client_id": reg["client_id"],
            "client_secret": reg["client_secret"],
        },
    )
    assert replay_ref.status_code == 400

    # New session + Connected AI Apps list & revoke in Settings API.
    apps = client.get("/api/me/oauth-apps", headers=hdr)
    assert apps.status_code == 200
    assert any(item["client_id"] == reg["client_id"] for item in apps.json()["data"]["items"])
    app_id = next(item["id"] for item in apps.json()["data"]["items"] if item["client_id"] == reg["client_id"])

    del_res = client.delete(f"/api/me/oauth-apps/{app_id}", headers=hdr)
    assert del_res.status_code == 200
    assert all(item["id"] != app_id for item in client.get("/api/me/oauth-apps", headers=hdr).json()["data"]["items"])


def test_oauth_revoke_endpoint_and_user_purge():
    _tok, hdr, uid = _register_user("purge")
    reg = _register_client("https://claude.ai/api/mcp/auth_callback", name="Claude Purge")
    verifier = "p_" + "a" * 50
    app_res = client.post(
        "/api/oauth/authorize/decision",
        json={
            "decision": "approve",
            "client_id": reg["client_id"],
            "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
            "response_type": "code",
            "scope": "studio:read",
            "code_challenge": _pkce(verifier),
            "code_challenge_method": "S256",
        },
        headers=hdr,
    )
    code = parse_qs(urlparse(app_res.json()["data"]["redirect_to"]).query)["code"][0]
    tok = client.post(
        "/api/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
            "client_id": reg["client_id"],
            "code_verifier": verifier,
        },
    ).json()

    # Revoke access token via RFC 7009 endpoint
    rev = client.post("/api/oauth/revoke", data={"token": tok["access_token"]})
    assert rev.status_code == 200
    assert client.get("/api/me/oauth-apps", headers=hdr).json()["data"]["items"] == []

    # Issue another grant & verify UserDataRepository.purge cleans OAuth rows.
    repo = OAuthRepository(get_db())
    app2 = client.post(
        "/api/oauth/authorize/decision",
        json={
            "decision": "approve",
            "client_id": reg["client_id"],
            "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
            "response_type": "code",
            "scope": "studio:read",
            "code_challenge": _pkce(verifier),
            "code_challenge_method": "S256",
        },
        headers=hdr,
    )
    assert app2.status_code == 200
    code2 = parse_qs(urlparse(app2.json()["data"]["redirect_to"]).query)["code"][0]
    tok2 = client.post(
        "/api/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code2,
            "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
            "client_id": reg["client_id"],
            "code_verifier": verifier,
        },
    ).json()
    assert tok2["access_token"].startswith("oat_")
    assert len(repo.list_active_for_user(uid, time.time())) == 1
    UserDataRepository(get_db()).purge(uid, runs=True)
    assert repo.list_active_for_user(uid, time.time()) == []


def test_demo_visitor_cannot_approve_oauth(monkeypatch):
    monkeypatch.setenv("STUDIO_DEMO_MODE", "true")
    reg = _register_client("https://claude.ai/api/mcp/auth_callback", name="Demo Check")
    from app.api.deps import oauth_service
    from app.core.errors import AppError

    with pytest.raises(AppError) as exc:
        oauth_service().decide_authorize(
            demo_service.VISITOR_ID,
            decision="approve",
            client_id=reg["client_id"],
            redirect_uri="https://claude.ai/api/mcp/auth_callback",
            response_type="code",
            scope="studio:read",
            code_challenge=_pkce("d_" + "a" * 50),
            code_challenge_method="S256",
            state=None,
            resource=None,
            base_url="http://testserver",
        )
    assert exc.value.code == "DEMO_READ_ONLY"


def test_migration_0079_mcp_oauth_upgrades_and_downgrades(tmp_path):
    db = Database(f"sqlite:///{tmp_path / 'oauth_mig.db'}")
    cfg = Config()
    cfg.set_main_option("script_location", os.path.normpath(MIGRATIONS_DIR))
    with db.engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
        tables = set(inspect(conn).get_table_names())
        assert {"oauth_clients", "oauth_codes", "oauth_tokens"} <= tables
        command.downgrade(cfg, "0078_storage_workflow_grants")
        tables_after = set(inspect(conn).get_table_names())
        assert not ({"oauth_clients", "oauth_codes", "oauth_tokens"} & tables_after)
        command.upgrade(cfg, "head")
    db.engine.dispose()
