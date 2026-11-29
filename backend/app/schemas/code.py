"""Code mode DTOs."""
from typing import Annotated, Literal, Optional
from pydantic import BaseModel, Field


class CodeTest(BaseModel):
    source: str = Field(max_length=64 * 1024)
    state: dict = Field(default_factory=dict)
    node: Optional[str] = Field(default=None, max_length=64)
    timeout: Optional[float] = Field(default=None, gt=0, le=3600)
    language: str = Field(default="python", max_length=32)
    environment_version_id: str | None = Field(default=None, max_length=32)


class CodeEnvironmentBuild(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    language: Literal["python", "typescript"]
    packages: list[Annotated[str, Field(min_length=1, max_length=160)]] = Field(min_length=1, max_length=25)
