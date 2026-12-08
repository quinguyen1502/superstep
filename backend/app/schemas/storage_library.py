"""Storage library input DTOs."""
from pydantic import BaseModel, Field


class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    team_id: str | None = Field(default=None, min_length=1, max_length=64)
