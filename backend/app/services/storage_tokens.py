"""Scoped API tokens (`sttok_...`) and public v1 Storage collection operations."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from secrets import token_urlsafe
from time import time
from typing import BinaryIO
from uuid import uuid4

from ..core import permissions as P
from ..core.errors import AppError
from ..models import StorageApiToken
from ..repositories.storage_tokens import StorageTokenRepository
from .audit_service import AuditService
from .pat_service import digest
from .storage_library import StorageService

STORAGE_TOKEN_PREFIX = "sttok_"
OPERATIONS = {"read", "write"}


def _allows(permission: str, operation: str) -> bool:
    return operation in OPERATIONS and permission in {operation, "read_write"}


def _clean_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned or len(cleaned) > 80 or any(unicodedata.category(ch) == "Cc" for ch in cleaned):
        raise AppError("STORAGE_NAME_INVALID")
    return cleaned


def _token_payload(token: StorageApiToken) -> dict:
    return {
        "id": token.id,
        "name": token.name,
        "permission": token.permission,
        "allow_delete": token.allow_delete,
        "prefix": token.prefix,
        "created": token.created,
    }


@dataclass(frozen=True)
class StorageApiPrincipal:
    collection_id: str
    token_id: str
    issuer_id: str
    permission: str
    allow_delete: bool


class StorageTokenService:
    def __init__(self, storage: StorageService, tokens: StorageTokenRepository, audit: AuditService | None = None):
        self.storage = storage
        self.tokens = tokens
        self.access = storage.access
        self.audit = audit

    def list(self, uid: str, collection_id: str) -> dict:
        self.storage.managed_collection(uid, collection_id)
        return {"items": [_token_payload(token) for token in self.tokens.list(collection_id)]}

    def issue(
        self,
        uid: str,
        collection_id: str,
        *,
        name: str,
        permission: str,
        allow_delete: bool,
    ) -> dict:
        self.storage.managed_collection(uid, collection_id)
        cleaned = _clean_name(name)
        secret = STORAGE_TOKEN_PREFIX + token_urlsafe(32)
        now = time()
        row = StorageApiToken(
            id=uuid4().hex,
            collection_id=collection_id,
            issuer_id=uid,
            name=cleaned,
            permission=permission,
            allow_delete=allow_delete,
            token_hash=digest(secret),
            prefix=secret[:11],
            created=now,
        )
        self.tokens.add(uid, collection_id, row)
        self._audit(uid, collection_id, "issue", token_id=row.id, permission=permission, allow_delete=allow_delete)
        return {**_token_payload(row), "token": secret}

    def rotate(self, uid: str, collection_id: str, token_id: str) -> dict:
        self.storage.managed_collection(uid, collection_id)
        secret = STORAGE_TOKEN_PREFIX + token_urlsafe(32)
        row = self.tokens.change(
            uid,
            collection_id,
            token_id,
            token_hash=digest(secret),
            prefix=secret[:11],
            created=time(),
        )
        self._audit(uid, collection_id, "rotate", token_id=token_id)
        return {**_token_payload(row), "token": secret}

    def revoke(self, uid: str, collection_id: str, token_id: str) -> dict:
        self.storage.managed_collection(uid, collection_id)
        self.tokens.change(uid, collection_id, token_id, revoked=time())
        self._audit(uid, collection_id, "revoke", token_id=token_id)
        return {"ok": True}

    def _audit(self, uid: str, collection_id: str, operation: str, **details) -> None:
        if self.audit is None:
            return
        self.audit.record(uid, f"storage.token_{operation}", "storage_collection", collection_id, **details)

    def authenticate(self, secret: str | None, collection_id: str, operation: str) -> StorageApiPrincipal:
        self.storage.available()
        if not secret:
            raise AppError("AUTH_REQUIRED")
        if not secret.startswith(STORAGE_TOKEN_PREFIX) or len(secret) > 100 or not secret.isascii():
            raise AppError("AUTH_TOKEN_INVALID")
        resolved = self.tokens.resolve(digest(secret))
        if resolved is None:
            raise AppError("AUTH_TOKEN_INVALID")
        token, collection = resolved
        if token.collection_id != collection_id:
            raise AppError("AUTH_TOKEN_INVALID")
        if self.access.role(token.issuer_id) is None or self.storage.repo.collection(token.issuer_id, collection.id) is None:
            raise AppError("AUTH_TOKEN_INVALID")
        if operation in ("write", "delete") and not self.access.can(token.issuer_id, P.RESOURCES_MANAGE):
            raise AppError("STORAGE_TOKEN_SCOPE")
        allowed = token.allow_delete if operation == "delete" else _allows(token.permission, operation)
        if not allowed:
            raise AppError("STORAGE_TOKEN_SCOPE")
        return StorageApiPrincipal(
            collection_id=collection.id,
            token_id=token.id,
            issuer_id=token.issuer_id,
            permission=token.permission,
            allow_delete=token.allow_delete,
        )

    def list_files(self, secret: str | None, collection_id: str, q: str, limit: int, offset: int) -> dict:
        principal = self.authenticate(secret, collection_id, "read")
        return self.storage.list_files(principal.issuer_id, principal.collection_id, q, limit, offset)

    def get_file(self, secret: str | None, collection_id: str, file_id: str) -> dict:
        principal = self.authenticate(secret, collection_id, "read")
        return self.storage.get_file(principal.issuer_id, principal.collection_id, file_id)

    def prepare_upload(self, secret: str | None, collection_id: str) -> StorageApiPrincipal:
        return self.authenticate(secret, collection_id, "write")

    def upload_file(
        self,
        principal: StorageApiPrincipal,
        name: str,
        content_type: str,
        source: BinaryIO,
        upload_key: str | None,
    ) -> dict:
        return self.storage.upload(principal.issuer_id, principal.collection_id, name, content_type, source, upload_key)

    def download_file(self, secret: str | None, collection_id: str, file_id: str):
        principal = self.authenticate(secret, collection_id, "read")
        return self.storage.download(principal.issuer_id, principal.collection_id, file_id)

    def delete_file(self, secret: str | None, collection_id: str, file_id: str) -> dict:
        principal = self.authenticate(secret, collection_id, "delete")
        self.storage.delete_file(principal.issuer_id, principal.collection_id, file_id)
        return {"ok": True, "id": file_id}
