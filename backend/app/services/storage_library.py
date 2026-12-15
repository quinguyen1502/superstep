"""Authorization, publication and retention for user-managed files."""
import re
import unicodedata
from hashlib import sha256
from time import time
from typing import BinaryIO
from uuid import uuid4
from ..core import config, permissions as P
from ..core.errors import AppError
from ..core.logging import get_logger
from ..models import StorageCollection, StorageFile
from ..repositories.storage_library import StorageRepository
from ..storage.base import CHUNK, StoreError
from ..storage.fs import FsStore
from ..storage.library import BACKENDS, OBJECT_DIRECTORY, file_id_from_key, library_store, object_key
from .access import AccessService

MIB = 1024 * 1024
STALE_AGE = 3600
SWEEP_BATCH = 100
UPLOAD_KEY = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
CONTENT_TYPE = re.compile(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+")
log = get_logger("storage-library")


def file_meta(row: StorageFile) -> dict:
    return {"id": row.id, "name": row.name, "content_type": row.content_type,
            "size": row.size, "created": row.created}


def contents_signature(chunks) -> tuple[int, str]:
    size, digest = 0, sha256()
    for chunk in chunks:
        size += len(chunk)
        digest.update(chunk)
    return size, digest.hexdigest()


class StorageService:
    def __init__(self, repo: StorageRepository, access: AccessService, get_store=library_store):
        self.repo, self.access, self.get_store = repo, access, get_store

    @staticmethod
    def available() -> None:
        if not config.storage_enabled():
            raise AppError("STORAGE_DISABLED")

    def _collection(self, uid: str, collection_id: str, *, write: bool = False) -> StorageCollection:
        self.available()
        collection = self.repo.collection(uid, collection_id)
        if collection is None:
            raise AppError("STORAGE_COLLECTION_NOT_FOUND")
        if write:
            self.access.require(uid, P.RESOURCES_MANAGE)
        return collection

    def _summary(self, row: StorageCollection, may_write: bool) -> dict:
        return {"id": row.id, "name": row.name, "team_id": row.team_id, "can_write": may_write,
                "created": row.created}

    def list_collections(self, uid: str, limit: int, offset: int) -> dict:
        self.available()
        rows = self.repo.collections(uid, limit + 1, offset)
        may_write = self.access.can(uid, P.RESOURCES_MANAGE)
        return {"items": [self._summary(row, may_write) for row in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None,
                "can_create": may_write}

    def create_collection(self, uid: str, name: str, team_id: str | None) -> dict:
        self.available()
        self.access.require(uid, P.RESOURCES_MANAGE)
        name = " ".join(name.split())
        if not name:
            raise AppError("STORAGE_NAME_INVALID")
        if team_id is not None and team_id not in self.access.teams.teams_of(uid):
            raise AppError("STORAGE_COLLECTION_NOT_FOUND")
        row = StorageCollection(id=uuid4().hex, name=name, name_key=name.casefold(), team_id=team_id,
                                owner_id=uid if team_id is None else None, created=time())
        if not self.repo.create_collection(row):
            raise AppError("STORAGE_NAME_TAKEN")
        return self._summary(row, True)

    def get_collection(self, uid: str, collection_id: str) -> dict:
        row = self._collection(uid, collection_id)
        count, size = self.repo.usage(row.id)
        return {**self._summary(row, self.access.can(uid, P.RESOURCES_MANAGE)),
                "usage": {"files": count, "bytes": size, "file_limit": config.storage_max_collection_files(),
                          "byte_limit": config.storage_max_collection_mb() * MIB,
                          "upload_byte_limit": config.storage_max_file_mb() * MIB}}

    def list_files(self, uid: str, collection_id: str, search: str, limit: int, offset: int) -> dict:
        self._collection(uid, collection_id)
        rows = self.repo.files(collection_id, search.strip().casefold(), limit + 1, offset)
        return {"items": [file_meta(row) for row in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None}

    def get_file(self, uid: str, collection_id: str, file_id: str) -> dict:
        return file_meta(self._file(uid, collection_id, file_id))

    def prepare_upload(self, uid: str, collection_id: str) -> None:
        self._collection(uid, collection_id, write=True)

    def upload(self, uid: str, collection_id: str, name: str, content_type: str, source: BinaryIO,
               upload_key: str | None) -> dict:
        self.prepare_upload(uid, collection_id)
        name = name.strip()
        if (not name or len(name) > 255 or name in (".", "..") or "/" in name or "\\" in name
                or any(unicodedata.category(ch) == "Cc" for ch in name)):
            raise AppError("STORAGE_NAME_INVALID")
        if upload_key is not None and not UPLOAD_KEY.fullmatch(upload_key):
            raise AppError("STORAGE_UPLOAD_KEY_INVALID")
        mime = content_type.partition(";")[0].strip().lower()
        mime = mime if len(mime) <= 127 and CONTENT_TYPE.fullmatch(mime) else "application/octet-stream"
        size, digest = contents_signature(iter(lambda: source.read(CHUNK), b""))
        source.seek(0)
        if size > config.storage_max_file_mb() * MIB:
            raise AppError("PAYLOAD_TOO_LARGE")
        backend = config.storage_backend()
        try:
            store, location = self.get_store(backend)
        except StoreError:
            raise AppError("STORAGE_BACKEND_UNAVAILABLE") from None
        row = StorageFile(id=uuid4().hex, collection_id=collection_id, uploaded_by=uid, upload_key=upload_key,
                          name=name, name_key=name.casefold(), content_type=mime, size=size, digest=digest,
                          backend=backend, location=location, status="pending", created=time())
        result = self.repo.reserve(row, config.storage_max_collection_mb() * MIB, config.storage_max_collection_files())
        if result.status == "missing":
            raise AppError("STORAGE_COLLECTION_NOT_FOUND")
        if result.status == "quota":
            raise AppError("STORAGE_QUOTA_EXCEEDED")
        if result.row is not None and result.status == "existing":
            old = result.row
            if (old.name, old.content_type, old.digest) != (name, mime, digest):
                raise AppError("STORAGE_UPLOAD_KEY_CONFLICT")
            if old.status != "ready":
                raise AppError("STORAGE_UPLOAD_PENDING")
            return file_meta(old)

        key = object_key(row.id)
        published = False
        try:
            store.put(key, source, mime)
            if contents_signature(store.open(key)) != (size, digest):
                raise StoreError("stored file checksum mismatch")
            self.prepare_upload(uid, collection_id)
            published = self.repo.publish(row)
            if not published:
                raise AppError("STORAGE_UPLOAD_PENDING")
        except StoreError:
            raise AppError("STORAGE_BACKEND_UNAVAILABLE") from None
        finally:
            if not published and (retired := self.repo.retire(collection_id, row.id, "pending")) is not None:
                self._purge(retired, store)
        return file_meta(row)

    def managed_collection(self, uid: str, collection_id: str) -> StorageCollection:
        """Return an authorized Storage collection for administrative or share writes."""
        return self._collection(uid, collection_id, write=True)

    def open_file_chunks(self, row: StorageFile):
        """Open a stored file stream or raise a uniform storage AppError."""
        self.available()
        try:
            return self._stored_backend(row).open(object_key(row.id))
        except StoreError as exc:
            code = "STORAGE_FILE_NOT_FOUND" if exc.missing else "STORAGE_BACKEND_UNAVAILABLE"
            raise AppError(code) from None

    def _file(self, uid: str, collection_id: str, file_id: str) -> StorageFile:
        self._collection(uid, collection_id)
        row = self.repo.file(collection_id, file_id)
        if row is None:
            raise AppError("STORAGE_FILE_NOT_FOUND")
        return row

    def _stored_backend(self, row: StorageFile):
        store, location = self.get_store(row.backend)
        if location != row.location:
            raise StoreError("the file belongs to a different Storage location")
        return store

    def download(self, uid: str, collection_id: str, file_id: str):
        row = self._file(uid, collection_id, file_id)
        return row, self.open_file_chunks(row)

    def delete_file(self, uid: str, collection_id: str, file_id: str) -> dict:
        self._collection(uid, collection_id, write=True)
        if (row := self.repo.retire(collection_id, file_id, "ready", uid)) is None:
            raise AppError("STORAGE_FILE_NOT_FOUND")
        self._purge(row)
        return {"ok": True}

    def delete_collection(self, uid: str, collection_id: str) -> dict:
        self._collection(uid, collection_id, write=True)
        if not self.repo.delete_empty_collection(uid, collection_id):
            raise AppError("STORAGE_COLLECTION_NOT_EMPTY")
        return {"ok": True}

    def _purge(self, row: StorageFile, store=None) -> None:
        try:
            store = store or self._stored_backend(row)
            store.delete(object_key(row.id))
        except StoreError:
            log.warning("Storage file cleanup is pending for %s", row.id)
            return
        self.repo.forget(row.id)

    def sweep(self, now: float | None = None) -> None:
        if not config.storage_enabled():
            return
        before = (time() if now is None else now) - STALE_AGE
        for row in self.repo.due(before, SWEEP_BATCH):
            retired = self.repo.retire(row.collection_id, row.id, "pending") if row.status == "pending" else row
            if retired is not None:
                self._purge(retired)
        for backend in BACKENDS:
            try:
                store, location = self.get_store(backend)
            except StoreError:
                continue
            batch = []
            try:
                if isinstance(store, FsStore):
                    store.remove_stale_parts(OBJECT_DIRECTORY, before)
                for key, modified in store.iter_keys():
                    if modified < before and (file_id := file_id_from_key(key)) is not None:
                        batch.append(file_id)
                        if len(batch) >= SWEEP_BATCH:
                            self._sweep_batch(store, location, batch)
                            batch = []
                if batch:
                    self._sweep_batch(store, location, batch)
            except StoreError:
                log.warning("Unable to sweep %s Storage objects", backend)

    def _sweep_batch(self, store, location: str, candidates: list[str]) -> None:
        known = self.repo.known(candidates, store.name, location)
        for file_id in set(candidates) - known:
            store.delete(object_key(file_id))
