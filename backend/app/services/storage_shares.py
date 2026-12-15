"""Manager-owned Storage public share links and their anonymous read boundary."""
from __future__ import annotations

import re
import unicodedata
from asyncio import to_thread
from dataclasses import dataclass
from secrets import token_urlsafe
from time import time
from uuid import uuid4

from ..core import config
from ..core.errors import AppError
from ..models import StorageCollection, StorageFile, StorageShare
from ..repositories.storage_shares import StorageShareRepository
from .audit_service import AuditService
from .pat_service import digest
from .rate_limit import RateLimiter
from .storage_library import StorageService, file_meta

STORAGE_SHARE_PREFIX = "stsh_"
STORAGE_SHARE_TOKEN = re.compile(rf"^{STORAGE_SHARE_PREFIX}[A-Za-z0-9_-]{{43}}$")
RATE_WINDOW = 60


def _share_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned or len(cleaned) > 120 or any(unicodedata.category(ch) == "Cc" for ch in cleaned):
        raise AppError("STORAGE_NAME_INVALID")
    return cleaned


def _file_is_ready(share: StorageShare, file: StorageFile | None) -> bool:
    return file is not None and file.collection_id == share.collection_id and file.status == "ready"


def _share_availability(share: StorageShare, file: StorageFile | None, now: float) -> tuple[bool, bool, bool]:
    expired = share.expires_at is not None and share.expires_at <= now
    file_ready = _file_is_ready(share, file) if share.file_id is not None else False
    available = (not expired) and (share.file_id is None or file_ready)
    return expired, file_ready, available


def _management_item(share: StorageShare, file: StorageFile | None, now: float) -> dict:
    expired, file_ready, available = _share_availability(share, file, now)
    return {
        "id": share.id,
        "name": share.name,
        "scope": "file" if share.file_id is not None else "collection",
        "file_id": share.file_id,
        "file_name": file.name if file_ready else None,
        "created": share.created,
        "updated": share.updated,
        "expires_at": share.expires_at,
        "expired": expired,
        "available": available,
    }


@dataclass(frozen=True)
class PublicStorageRead:
    share: StorageShare
    collection: StorageCollection
    file: StorageFile | None
    token_hash: str


class StorageShareService:
    def __init__(
        self,
        storage: StorageService,
        shares: StorageShareRepository,
        limiter: RateLimiter,
        audit: AuditService | None = None,
    ):
        self.storage = storage
        self.shares = shares
        self.limiter = limiter
        self.audit = audit

    def list(self, uid: str, collection_id: str, limit: int, offset: int) -> dict:
        self.storage.managed_collection(uid, collection_id)
        rows = self.shares.list(collection_id, limit + 1, offset)
        now = time()
        return {
            "items": [_management_item(share, file, now) for share, file in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None,
        }

    def create(
        self,
        uid: str,
        collection_id: str,
        *,
        name: str,
        file_id: str | None,
        expires_in_hours: int | None,
    ) -> dict:
        self.storage.managed_collection(uid, collection_id)
        cleaned = _share_name(name)
        token = STORAGE_SHARE_PREFIX + token_urlsafe(32)
        now = time()
        expires_at = now + expires_in_hours * 3600 if expires_in_hours is not None else None
        share = StorageShare(
            id=uuid4().hex,
            collection_id=collection_id,
            file_id=file_id,
            name=cleaned,
            token_hash=digest(token),
            expires_at=expires_at,
            created=now,
            updated=now,
        )
        target = self.shares.add(uid, collection_id, share)
        self._audit(uid, share, "create")
        return {**_management_item(share, target, now), "token": token}

    def rotate(self, uid: str, collection_id: str, share_id: str) -> dict:
        self.storage.managed_collection(uid, collection_id)
        current, target = self.shares.get(collection_id, share_id)
        now = time()
        _, _, available = _share_availability(current, target, now)
        if not available:
            raise AppError("STORAGE_SHARE_NOT_FOUND")
        token = STORAGE_SHARE_PREFIX + token_urlsafe(32)
        share, target = self.shares.change(
            uid,
            collection_id,
            share_id,
            token_hash=digest(token),
            updated=now,
        )
        self._audit(uid, share, "rotate")
        return {**_management_item(share, target, now), "token": token}

    def revoke(self, uid: str, collection_id: str, share_id: str) -> dict:
        self.storage.managed_collection(uid, collection_id)
        now = time()
        share, _ = self.shares.change(uid, collection_id, share_id, revoked=now, updated=now)
        self._audit(uid, share, "revoke")
        return {"ok": True}

    def _audit(self, uid: str, share: StorageShare, operation: str) -> None:
        if self.audit is None:
            return
        self.audit.record(
            uid,
            f"share.storage_{operation}",
            "storage_share",
            share.id,
            label=share.name,
            collection_id=share.collection_id,
            file_id=share.file_id,
        )

    async def _limit(self, key: str, limit: int) -> None:
        allowed, retry = await self.limiter.hit(key, limit, RATE_WINDOW)
        if not allowed:
            raise AppError("RATE_LIMITED", retry_after=retry, headers={"Retry-After": str(retry)})

    async def authorize(self, secret: str, ip: str) -> PublicStorageRead:
        await self._limit(f"pubstorage-ip:{digest(ip)}", config.public_storage_rate_ip())
        if not config.storage_enabled() or not STORAGE_SHARE_TOKEN.fullmatch(secret):
            raise AppError("STORAGE_SHARE_NOT_FOUND")
        token_hash = digest(secret)
        found = await to_thread(self.shares.resolve, token_hash)
        if found is None:
            raise AppError("STORAGE_SHARE_NOT_FOUND")
        share, collection, file = found
        await self._limit(f"pubstorage-link:{share.id}", config.public_storage_rate_link())
        if share.expires_at is not None and share.expires_at <= time():
            raise AppError("STORAGE_SHARE_NOT_FOUND")
        if share.file_id is not None and not _file_is_ready(share, file):
            raise AppError("STORAGE_SHARE_NOT_FOUND")
        return PublicStorageRead(share=share, collection=collection, file=file, token_hash=token_hash)

    def metadata(self, public: PublicStorageRead) -> dict:
        return {
            "name": public.share.name,
            "scope": "file" if public.share.file_id is not None else "collection",
            "expires_at": public.share.expires_at,
            "file": file_meta(public.file) if public.share.file_id is not None and public.file is not None else None,
        }

    def list_files(self, public: PublicStorageRead, q: str, limit: int, offset: int) -> dict:
        self.storage.available()
        if public.share.file_id is not None:
            raise AppError("STORAGE_SHARE_NOT_FOUND")
        rows = self.storage.repo.files(public.collection.id, q.strip().casefold(), limit + 1, offset)
        if not self.shares.is_current(public.collection.id, None, public.token_hash, time()):
            raise AppError("STORAGE_SHARE_NOT_FOUND")
        return {
            "items": [file_meta(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None,
        }

    def download(self, public: PublicStorageRead, file_id: str | None = None):
        self.storage.available()
        if public.share.file_id is not None:
            if file_id is not None and file_id != public.share.file_id:
                raise AppError("STORAGE_SHARE_NOT_FOUND")
            row = public.file
            if row is None:
                raise AppError("STORAGE_SHARE_NOT_FOUND")
        else:
            if not file_id:
                raise AppError("STORAGE_SHARE_NOT_FOUND")
            row = self.storage.repo.file(public.collection.id, file_id)
            if row is None:
                raise AppError("STORAGE_FILE_NOT_FOUND")
        if not self.shares.is_current(public.collection.id, public.share.file_id, public.token_hash, time()):
            raise AppError("STORAGE_SHARE_NOT_FOUND")
        return row, self.storage.open_file_chunks(row)
