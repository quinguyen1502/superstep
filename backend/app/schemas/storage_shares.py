"""Request schemas for Storage public share management and public file reads."""
from pydantic import BaseModel, ConfigDict, Field


class StorageShareCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(min_length=1, max_length=120)
    file_id: str | None = Field(default=None, min_length=1, max_length=64)
    expires_in_hours: int | None = Field(default=None, ge=1, le=8760)


class StorageSharePagination(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class StorageShareFilesQuery(StorageSharePagination):
    q: str = Field(default="", max_length=255)
