"""Byte stores scoped to the private file library."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import re
from ..core import config
from .base import AttachmentStore, StoreError
from .fs import FsStore
from .s3 import S3Store

BACKENDS = ("fs", "s3")
OBJECT_DIRECTORY = "files"
_OBJECT_SUFFIX = ".blob"
_OBJECT_KEY = re.compile(rf"{OBJECT_DIRECTORY}/([a-f0-9]{{32}}){re.escape(_OBJECT_SUFFIX)}")


def object_key(file_id: str) -> str:
    # The suffix keeps every library key outside the chat attachment sweeper's key shape.
    return f"{OBJECT_DIRECTORY}/{file_id}{_OBJECT_SUFFIX}"


def file_id_from_key(key: str) -> str | None:
    match = _OBJECT_KEY.fullmatch(key)
    return match[1] if match else None


@lru_cache(maxsize=8)
def _build(name: str, settings: tuple, protected: tuple) -> tuple[AttachmentStore, str]:
    if name == "fs":
        store = FsStore(settings[0], protected)
        endpoint = ""
    else:
        values = dict(settings)
        if not values["bucket"]:
            raise StoreError("the Storage S3 bucket is not configured")
        endpoint = values["endpoint"].rstrip("/")
        values["prefix"] = "/".join(p for p in (values["prefix"].strip("/"), "storage-library") if p)
        try:
            store = S3Store(**values)
        except Exception as exc:
            raise StoreError(f"unable to configure S3 Storage ({type(exc).__name__})") from None
    if reason := store.unsafe():
        raise StoreError(reason)
    # Include the provider identity so changing S3 endpoints cannot silently select a different bucket.
    location = sha256(f"{endpoint}\n{store.location}".encode()).hexdigest()
    return store, location


def library_store(name: str) -> tuple[AttachmentStore, str]:
    if name == "fs":
        path = Path(config.storage_fs_path()).resolve()
        chat = Path(config.attachment_fs_path()).resolve()
        if path == chat or path in chat.parents or chat in path.parents:
            raise StoreError("the Storage folder must be separate from the chat attachment folder")
        return _build(name, (str(path),), tuple(config.data_paths()))
    if name == "s3":
        return _build(name, tuple(config.storage_s3().items()), ())
    raise StoreError("select fs or s3 for Storage")
