"""Schemas for Storage collection API token management and public v1 Storage API."""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from .envelope import Envelope


class StorageTokenCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(min_length=1, max_length=80)
    permission: Literal["read", "write", "read_write"] = "read"
    allow_delete: bool = False


class StoragePublicFile(BaseModel):
    """Metadata of a ready file stored inside a Storage collection."""

    id: str = Field(..., examples=["f1a2b3c4d5e6"])
    name: str = Field(..., examples=["notes.txt"])
    content_type: str = Field(..., examples=["text/plain"])
    size: int = Field(..., ge=0, examples=[1024])
    created: float = Field(..., description="Unix time (seconds).", examples=[1761292800.0])


class StoragePublicFileList(BaseModel):
    """Paginated listing of ready files inside a Storage collection."""

    items: list[StoragePublicFile]
    next_offset: Optional[int] = Field(None, ge=0, examples=[50])


class StoragePublicDeleted(BaseModel):
    """Confirmation returned after deleting a file with an authorized token."""

    ok: bool = Field(True, examples=[True])
    id: str = Field(..., examples=["f1a2b3c4d5e6"])


class StoragePublicFileEnvelope(Envelope[StoragePublicFile]):
    """Success envelope carrying a single Storage file record."""


class StoragePublicFileListEnvelope(Envelope[StoragePublicFileList]):
    """Success envelope carrying a page of Storage file records."""


class StoragePublicDeletedEnvelope(Envelope[StoragePublicDeleted]):
    """Success envelope carrying file deletion confirmation."""
