"""OAuth 2.1 with PKCE (S256), Dynamic Client Registration (RFC 7591), metadata discovery, and revocation."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
import uuid
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ..core import config
from ..core.errors import AppError
from ..models import OAuthClient, OAuthCode, OAuthToken
from ..repositories import OAuthRepository, UserRepository
from . import demo_service
from .auth_service import LAST_USED_EVERY, public_user

ACCESS_PREFIX = "oat_"
REFRESH_PREFIX = "ort_"
CLIENT_PREFIX = "oac_"
CODE_PREFIX = "oacd_"
SCOPES = ("studio:read", "studio:write")
DEFAULT_SCOPE = "studio:read studio:write"
AUTH_METHODS = ("none", "client_secret_post", "client_secret_basic")
CODE_TTL = 300
ACCESS_TTL = 3600
REFRESH_TTL = 30 * 86400
DCR_LIMIT, DCR_WINDOW = 20, 3600
NAME_MAX, REDIRECT_MAX, URI_MAX = 120, 20, 2048
VERIFIER_RE = re.compile(r"^[A-Za-z0-9\-._~]{43,128}$")
LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class OAuthProtocolError(Exception):
    """RFC 6749 / RFC 7591 protocol error rendered directly as {error, error_description}."""

    def __init__(self, error: str, description: str, status: int = 400):
        super().__init__(description)
        self.error = error
        self.description = description
        self.status = status

    def to_dict(self) -> dict:
        return {"error": self.error, "error_description": self.description}


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def validate_redirect_uri(uri: object) -> str:
    if not isinstance(uri, str) or not uri or uri != uri.strip() or len(uri) > URI_MAX:
        raise AppError("OAUTH_REDIRECT_INVALID")
    if any(ord(ch) < 32 for ch in uri):
        raise AppError("OAUTH_REDIRECT_INVALID")
    parts = urlsplit(uri)
    if parts.fragment or parts.username or parts.password or not parts.hostname:
        raise AppError("OAUTH_REDIRECT_INVALID")
    if parts.scheme == "https":
        return uri
    if parts.scheme == "http" and parts.hostname.lower() in LOOPBACK_HOSTS:
        return uri
    raise AppError("OAUTH_REDIRECT_INVALID")


def verify_pkce_s256(verifier: object, challenge: str) -> bool:
    if not isinstance(verifier, str) or not VERIFIER_RE.fullmatch(verifier):
        return False
    computed = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return hmac.compare_digest(computed, challenge)


def parse_scopes(raw: Optional[str]) -> list[str]:
    if not raw or not raw.strip():
        return list(SCOPES)
    parts = [p for p in raw.strip().split() if p]
    if not parts or any(p not in SCOPES for p in parts):
        raise AppError("OAUTH_REQUEST_INVALID")
    seen: list[str] = []
    for p in parts:
        if p not in seen:
            seen.append(p)
    return seen


def _append_query(url: str, params: dict[str, str]) -> str:
    parts = urlsplit(url)
    existing = parse_qsl(parts.query, keep_blank_values=True)
    merged = existing + list(params.items())
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(merged), ""))


def _norm_resource(resource: Optional[str]) -> Optional[str]:
    if resource is None or not resource.strip():
        return None
    r = resource.strip().rstrip("/")
    parts = urlsplit(r)
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.fragment:
        raise AppError("OAUTH_REQUEST_INVALID")
    return r


class OAuthService:
    def __init__(self, repo: OAuthRepository, users: UserRepository, limiter=None, audit=None):
        self.repo, self.users, self.limiter, self.audit = repo, users, limiter, audit

    @staticmethod
    def protected_resource_metadata(base_url: str) -> dict:
        base = base_url.rstrip("/")
        return {
            "resource": f"{base}/mcp/studio",
            "authorization_servers": [base],
            "scopes_supported": list(SCOPES),
            "bearer_methods_supported": ["header"],
            "resource_name": "Superstep Studio MCP",
        }

    @staticmethod
    def authorization_server_metadata(base_url: str) -> dict:
        base = base_url.rstrip("/")
        return {
            "issuer": base,
            "authorization_endpoint": f"{base}/oauth/authorize",
            "token_endpoint": f"{base}/api/oauth/token",
            "registration_endpoint": f"{base}/api/oauth/register",
            "revocation_endpoint": f"{base}/api/oauth/revoke",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": list(AUTH_METHODS),
            "scopes_supported": list(SCOPES),
        }

    async def register_client_from(self, ip: str, payload: dict) -> dict:
        if self.limiter is not None:
            ok, retry = await self.limiter.hit(f"oauth-dcr:{ip}", DCR_LIMIT, DCR_WINDOW)
            if not ok:
                raise AppError("RATE_LIMITED", headers={"Retry-After": str(retry)}, retry_after=retry)
        return await asyncio.to_thread(self.register_client, payload)

    def register_client(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise OAuthProtocolError("invalid_client_metadata", "Registration payload must be a JSON object")
        uris = payload.get("redirect_uris")
        if not isinstance(uris, list) or not 1 <= len(uris) <= REDIRECT_MAX:
            raise OAuthProtocolError("invalid_redirect_uri", "Provide 1 to 20 redirect_uris")
        cleaned_uris: list[str] = []
        for u in uris:
            try:
                cleaned_uris.append(validate_redirect_uri(u))
            except AppError:
                raise OAuthProtocolError("invalid_redirect_uri", f"Invalid redirect URI: {u!r}") from None
        raw_name = payload.get("client_name")
        name = " ".join(str(raw_name or "").split())[:NAME_MAX] if isinstance(raw_name, str) and raw_name.strip() else "MCP Client"
        method = payload.get("token_endpoint_auth_method") or "none"
        if method not in AUTH_METHODS:
            raise OAuthProtocolError("invalid_client_metadata", f"Unsupported token_endpoint_auth_method: {method!r}")
        cid = CLIENT_PREFIX + secrets.token_urlsafe(16)
        raw_secret = secrets.token_urlsafe(32) if method != "none" else None
        now = time.time()
        row = OAuthClient(
            client_id=cid,
            client_name=name,
            redirect_uris=json.dumps(cleaned_uris),
            client_secret_hash=digest(raw_secret) if raw_secret else None,
            token_endpoint_auth_method=method,
            created=now,
        )
        self.repo.add_client(row)
        out = {
            "client_id": cid,
            "client_name": name,
            "redirect_uris": cleaned_uris,
            "token_endpoint_auth_method": method,
            "client_id_issued_at": int(now),
        }
        if raw_secret is not None:
            out["client_secret"] = raw_secret
            out["client_secret_expires_at"] = 0
        return out

    def _require_registered_client(self, client_id: Optional[str], redirect_uri: Optional[str]) -> tuple[OAuthClient, str]:
        if not client_id:
            raise AppError("OAUTH_CLIENT_INVALID")
        client = self.repo.get_client(client_id)
        if client is None:
            raise AppError("OAUTH_CLIENT_INVALID")
        uris = json.loads(client.redirect_uris or "[]")
        if not redirect_uri or redirect_uri not in uris:
            raise AppError("OAUTH_REDIRECT_INVALID")
        return client, validate_redirect_uri(redirect_uri)

    def _check_authorize_params(self, user_id: str, *, client_id: str, redirect_uri: str, response_type: str,
                                scope: Optional[str], code_challenge: str, code_challenge_method: str,
                                resource: Optional[str], base_url: str) -> tuple[OAuthClient, str, list[str], Optional[str]]:
        if config.demo_mode() and demo_service.is_visitor(user_id):
            raise AppError("DEMO_READ_ONLY")
        client, ruri = self._require_registered_client(client_id, redirect_uri)
        if response_type != "code" or code_challenge_method != "S256" or not (code_challenge and code_challenge.strip()):
            raise AppError("OAUTH_REQUEST_INVALID")
        scopes = parse_scopes(scope)
        res = _norm_resource(resource)
        if res is not None:
            base = base_url.rstrip("/")
            if res not in (base, f"{base}/mcp/studio"):
                raise AppError("OAUTH_REQUEST_INVALID")
        return client, ruri, scopes, res

    def inspect_authorize(self, user_id: str, *, client_id: str, redirect_uri: str, response_type: str,
                          scope: Optional[str], code_challenge: str, code_challenge_method: str,
                          state: Optional[str], resource: Optional[str], base_url: str) -> dict:
        client, ruri, scopes, res = self._check_authorize_params(
            user_id, client_id=client_id, redirect_uri=redirect_uri, response_type=response_type,
            scope=scope, code_challenge=code_challenge, code_challenge_method=code_challenge_method,
            resource=resource, base_url=base_url,
        )
        return {
            "client_id": client.client_id,
            "client_name": client.client_name,
            "redirect_host": urlsplit(ruri).netloc,
            "scopes": scopes,
            "state": state,
            "resource": res,
        }

    def decide_authorize(self, user_id: str, *, decision: str, client_id: str, redirect_uri: str, response_type: str,
                         scope: Optional[str], code_challenge: str, code_challenge_method: str,
                         state: Optional[str], resource: Optional[str], base_url: str) -> dict:
        if decision not in ("approve", "deny"):
            raise AppError("OAUTH_REQUEST_INVALID")
        client, ruri, scopes, res = self._check_authorize_params(
            user_id, client_id=client_id, redirect_uri=redirect_uri, response_type=response_type,
            scope=scope, code_challenge=code_challenge, code_challenge_method=code_challenge_method,
            resource=resource, base_url=base_url,
        )
        extra = {"state": state} if state else {}
        if decision == "deny":
            return {"redirect_to": _append_query(ruri, {"error": "access_denied", **extra})}
        now = time.time()
        self.repo.delete_expired_codes(now - CODE_TTL)
        raw_code = CODE_PREFIX + secrets.token_urlsafe(24)
        self.repo.add_code(OAuthCode(
            code_hash=digest(raw_code),
            client_id=client.client_id,
            user_id=user_id,
            redirect_uri=ruri,
            scope=" ".join(scopes),
            code_challenge=code_challenge.strip(),
            code_challenge_method="S256",
            resource=res,
            expires=now + CODE_TTL,
            used=None,
            created=now,
        ))
        if self.audit is not None:
            self.audit.record(user_id, "oauth.authorize", "oauth_client", client.client_id, client_name=client.client_name, scope=" ".join(scopes))
        return {"redirect_to": _append_query(ruri, {"code": raw_code, **extra})}

    def _authenticate_client(self, client_id: Optional[str], client_secret: Optional[str]) -> OAuthClient:
        if not client_id:
            raise OAuthProtocolError("invalid_client", "Missing client_id", status=401)
        client = self.repo.get_client(client_id)
        if client is None:
            raise OAuthProtocolError("invalid_client", "Unknown client_id", status=401)
        if client.token_endpoint_auth_method != "none":
            if not client_secret or not client.client_secret_hash or not hmac.compare_digest(digest(client_secret), client.client_secret_hash):
                raise OAuthProtocolError("invalid_client", "Invalid client credentials", status=401)
        return client

    def _mint_pair(self, *, client_id: str, user_id: str, scope: str, resource: Optional[str], now: float) -> tuple[OAuthToken, str, str]:
        raw_access = ACCESS_PREFIX + secrets.token_urlsafe(32)
        raw_refresh = REFRESH_PREFIX + secrets.token_urlsafe(32)
        row = OAuthToken(
            id="oa-" + uuid.uuid4().hex[:12],
            client_id=client_id,
            user_id=user_id,
            access_hash=digest(raw_access),
            refresh_hash=digest(raw_refresh),
            scope=scope,
            resource=resource,
            access_expires=now + ACCESS_TTL,
            refresh_expires=now + REFRESH_TTL,
            created=now,
            last_used=None,
            revoked=None,
        )
        return row, raw_access, raw_refresh

    def exchange_token(self, *, grant_type: Optional[str], code: Optional[str], redirect_uri: Optional[str],
                       client_id: Optional[str], client_secret: Optional[str], code_verifier: Optional[str],
                       refresh_token: Optional[str], resource: Optional[str], scope: Optional[str]) -> dict:
        client = self._authenticate_client(client_id, client_secret)
        now = time.time()
        if grant_type == "authorization_code":
            if not code or not redirect_uri or not code_verifier:
                raise OAuthProtocolError("invalid_request", "code, redirect_uri, and code_verifier are required")
            claimed = self.repo.claim_code(digest(code), now)
            if claimed is None or claimed.client_id != client.client_id or claimed.redirect_uri != redirect_uri or claimed.expires < now:
                raise OAuthProtocolError("invalid_grant", "Authorization code is invalid or expired")
            if not verify_pkce_s256(code_verifier, claimed.code_challenge):
                raise OAuthProtocolError("invalid_grant", "PKCE verification failed")
            if claimed.resource and resource and resource.strip().rstrip("/") != claimed.resource:
                raise OAuthProtocolError("invalid_target", "Requested resource does not match authorization grant")
            user = self.users.get_by_id(claimed.user_id)
            if user is None or not user.active or (config.demo_mode() and demo_service.is_visitor(user.id)):
                raise OAuthProtocolError("invalid_grant", "Account is unavailable")
            row, raw_access, raw_refresh = self._mint_pair(
                client_id=client.client_id, user_id=user.id, scope=claimed.scope, resource=claimed.resource, now=now,
            )
            self.repo.add_token(row)
            return {
                "access_token": raw_access,
                "token_type": "Bearer",
                "expires_in": ACCESS_TTL,
                "refresh_token": raw_refresh,
                "scope": row.scope,
            }
        if grant_type == "refresh_token":
            if not refresh_token:
                raise OAuthProtocolError("invalid_request", "refresh_token is required")
            old = self.repo.by_refresh_hash(digest(refresh_token))
            if old is None or old.revoked is not None or old.refresh_expires < now or old.client_id != client.client_id:
                raise OAuthProtocolError("invalid_grant", "Refresh token is invalid or expired")
            user = self.users.get_by_id(old.user_id)
            if user is None or not user.active or (config.demo_mode() and demo_service.is_visitor(user.id)):
                raise OAuthProtocolError("invalid_grant", "Account is unavailable")
            granted_scopes = old.scope.split()
            if scope and scope.strip():
                req = parse_scopes(scope)
                if not set(req) <= set(granted_scopes):
                    raise OAuthProtocolError("invalid_scope", "Requested scope exceeds original grant")
                chosen_scope = " ".join(req)
            else:
                chosen_scope = old.scope
            new_row, raw_access, raw_refresh = self._mint_pair(
                client_id=client.client_id, user_id=user.id, scope=chosen_scope, resource=old.resource, now=now,
            )
            if self.repo.rotate_token(old.id, new_row, now) is None:
                raise OAuthProtocolError("invalid_grant", "Refresh token is invalid or expired")
            return {
                "access_token": raw_access,
                "token_type": "Bearer",
                "expires_in": ACCESS_TTL,
                "refresh_token": raw_refresh,
                "scope": chosen_scope,
            }
        raise OAuthProtocolError("unsupported_grant_type", "Unsupported grant_type")

    def revoke_token(self, token: Optional[str]) -> None:
        if token and token.strip():
            self.repo.revoke_by_hash(digest(token.strip()), time.time())

    def authenticate(self, token: str) -> tuple[dict, set[str]]:
        if not token or not token.startswith(ACCESS_PREFIX):
            raise AppError("AUTH_TOKEN_INVALID")
        row = self.repo.by_access_hash(digest(token))
        now = time.time()
        if row is None or row.revoked is not None or row.access_expires < now:
            raise AppError("AUTH_TOKEN_INVALID")
        user = self.users.get_by_id(row.user_id)
        if user is None:
            raise AppError("AUTH_TOKEN_INVALID")
        if not user.active:
            raise AppError("AUTH_ACCOUNT_DISABLED")
        if row.last_used is None or now - row.last_used >= LAST_USED_EVERY:
            self.repo.touch_token(row.id, now)
        scopes = {s for s in row.scope.split() if s in SCOPES}
        return public_user(user), scopes

    def list_connections(self, user_id: str) -> dict:
        now = time.time()
        rows = self.repo.list_active_for_user(user_id, now)
        return {
            "items": [
                {
                    "id": tok.id,
                    "client_id": tok.client_id,
                    "client_name": client_name,
                    "scopes": [s for s in tok.scope.split() if s],
                    "created": tok.created,
                    "last_used": tok.last_used,
                    "expires": tok.refresh_expires,
                }
                for tok, client_name in rows
            ]
        }

    def revoke_connection(self, user_id: str, grant_id: str) -> dict:
        row = self.repo.get_token(grant_id)
        if row is None or row.user_id != user_id or row.revoked is not None:
            raise AppError("OAUTH_GRANT_NOT_FOUND")
        self.repo.revoke_token(grant_id, time.time())
        if self.audit is not None:
            self.audit.record(user_id, "oauth.revoke", "oauth_token", grant_id, client_id=row.client_id)
        return {"ok": True}
