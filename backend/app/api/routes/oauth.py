"""OAuth 2.1 metadata discovery, Dynamic Client Registration, token/revoke, and consent UI endpoints."""
from __future__ import annotations

import base64
from typing import Literal, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ...core import config
from ...core.client_ip import client_ip
from ...services.oauth_service import OAuthProtocolError
from ..deps import current_user, oauth_service

router = APIRouter(tags=["oauth"])


def public_origin(request: Request) -> str:
    """Resolve the external Studio origin for OAuth metadata and resource indicators."""
    if base := config.public_url():
        return base
    scheme = request.url.scheme
    fwd_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if fwd_proto in ("http", "https"):
        scheme = fwd_proto
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc).split(",")[0].strip()
    return f"{scheme}://{host}".rstrip("/")


def _basic_credentials(auth_header: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if not auth_header or not auth_header.lower().startswith("basic "):
        return None, None
    try:
        raw = base64.b64decode(auth_header[6:].strip()).decode("utf-8")
        cid, sep, secret = raw.partition(":")
        if not sep:
            return None, None
        return unquote(cid), unquote(secret)
    except Exception:
        return None, None


async def _form_or_json(request: Request) -> dict:
    ctype = (request.headers.get("content-type") or "").lower()
    if "application/json" in ctype:
        try:
            body = await request.json()
            return body if isinstance(body, dict) else {}
        except Exception:
            return {}
    try:
        form = await request.form()
        return {k: str(v) for k, v in form.items()}
    except Exception:
        return {}


class AuthorizeDecisionIn(BaseModel):
    decision: Literal["approve", "deny"]
    client_id: str = Field(max_length=120)
    redirect_uri: str = Field(max_length=2048)
    response_type: str = Field(default="code", max_length=40)
    scope: Optional[str] = Field(default=None, max_length=256)
    code_challenge: str = Field(max_length=256)
    code_challenge_method: str = Field(default="S256", max_length=20)
    state: Optional[str] = Field(default=None, max_length=512)
    resource: Optional[str] = Field(default=None, max_length=2048)


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp/studio")
def protected_resource_metadata(request: Request, svc=Depends(oauth_service)):
    return JSONResponse(svc.protected_resource_metadata(public_origin(request)))


@router.get("/.well-known/oauth-authorization-server")
def authorization_server_metadata(request: Request, svc=Depends(oauth_service)):
    return JSONResponse(svc.authorization_server_metadata(public_origin(request)))


@router.post("/api/oauth/register")
async def register_client(request: Request, svc=Depends(oauth_service)):
    try:
        payload = await request.json()
    except Exception:
        payload = None
    ip = client_ip(request.client.host if request.client else None, request.headers.get("x-forwarded-for"))
    try:
        out = await svc.register_client_from(ip, payload)
        return JSONResponse(out, status_code=201)
    except OAuthProtocolError as exc:
        return JSONResponse(exc.to_dict(), status_code=exc.status)


@router.post("/api/oauth/token")
async def exchange_token(request: Request, svc=Depends(oauth_service)):
    data = await _form_or_json(request)
    basic_id, basic_secret = _basic_credentials(request.headers.get("authorization"))
    client_id = data.get("client_id") or basic_id
    client_secret = data.get("client_secret") if data.get("client_secret") is not None else basic_secret
    try:
        out = svc.exchange_token(
            grant_type=data.get("grant_type"),
            code=data.get("code"),
            redirect_uri=data.get("redirect_uri"),
            client_id=client_id,
            client_secret=client_secret,
            code_verifier=data.get("code_verifier"),
            refresh_token=data.get("refresh_token"),
            resource=data.get("resource"),
            scope=data.get("scope"),
        )
        return JSONResponse(out, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})
    except OAuthProtocolError as exc:
        return JSONResponse(exc.to_dict(), status_code=exc.status, headers={"Cache-Control": "no-store"})


@router.post("/api/oauth/revoke")
async def revoke_token(request: Request, svc=Depends(oauth_service)):
    data = await _form_or_json(request)
    svc.revoke_token(data.get("token"))
    return JSONResponse({"ok": True})


@router.get("/api/oauth/authorize/info")
def authorize_info(
    request: Request,
    client_id: str = Query(..., max_length=120),
    redirect_uri: str = Query(..., max_length=2048),
    response_type: str = Query("code", max_length=40),
    scope: Optional[str] = Query(None, max_length=256),
    code_challenge: str = Query(..., max_length=256),
    code_challenge_method: str = Query("S256", max_length=20),
    state: Optional[str] = Query(None, max_length=512),
    resource: Optional[str] = Query(None, max_length=2048),
    user=Depends(current_user),
    svc=Depends(oauth_service),
):
    return svc.inspect_authorize(
        user["id"],
        client_id=client_id,
        redirect_uri=redirect_uri,
        response_type=response_type,
        scope=scope,
        code_challenge=code_challenge,
        code_challenge_method=code_challenge_method,
        state=state,
        resource=resource,
        base_url=public_origin(request),
    )


@router.post("/api/oauth/authorize/decision")
def authorize_decision(body: AuthorizeDecisionIn, request: Request, user=Depends(current_user), svc=Depends(oauth_service)):
    return svc.decide_authorize(
        user["id"],
        decision=body.decision,
        client_id=body.client_id,
        redirect_uri=body.redirect_uri,
        response_type=body.response_type,
        scope=body.scope,
        code_challenge=body.code_challenge,
        code_challenge_method=body.code_challenge_method,
        state=body.state,
        resource=body.resource,
        base_url=public_origin(request),
    )


@router.get("/api/me/oauth-apps")
def list_oauth_apps(user=Depends(current_user), svc=Depends(oauth_service)):
    return svc.list_connections(user["id"])


@router.delete("/api/me/oauth-apps/{grant_id}")
def revoke_oauth_app(grant_id: str, user=Depends(current_user), svc=Depends(oauth_service)):
    return svc.revoke_connection(user["id"], grant_id)
