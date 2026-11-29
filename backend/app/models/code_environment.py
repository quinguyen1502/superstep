"""Immutable Code environment versions and their build state."""
from sqlalchemy import Float, Index, Integer, JSON, String, Text, UniqueConstraint, column
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base


_building = column("status") == "building"


class CodeEnvironment(Base):
    __tablename__ = "code_environments"
    __table_args__ = (
        UniqueConstraint("language", "name", "version", name="uq_code_environment_version"),
        Index("uq_code_environment_building", "status", unique=True, sqlite_where=_building, postgresql_where=_building),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(String(16))
    version: Mapped[int] = mapped_column(Integer)
    packages: Mapped[list[str]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16))
    created: Mapped[float] = mapped_column(Float)
    image: Mapped[str | None] = mapped_column(String(71))
    error: Mapped[str | None] = mapped_column(Text)
