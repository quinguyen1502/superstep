"""Storage library input DTOs."""
from typing import Literal
from pydantic import BaseModel, Field

StorageGrantPermission = Literal["read", "write", "read_write"]


class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    team_id: str | None = Field(default=None, min_length=1, max_length=64)


class GrantUpsert(BaseModel):
    permission: StorageGrantPermission = "read"
