from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, Index, String, false
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class StorageApiToken(Base):
    """Scoped Bearer credential (`sttok_...`) granting access to one Storage collection."""

    __tablename__ = "storage_api_tokens"
    __table_args__ = (
        CheckConstraint("permission IN ('read', 'write', 'read_write')", name="ck_storage_tokens_permission"),
        Index("ix_storage_tokens_collection", "collection_id"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    collection_id: Mapped[str] = mapped_column(ForeignKey("storage_collections.id", ondelete="CASCADE"), nullable=False)
    issuer_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(nullable=False)
    permission: Mapped[str] = mapped_column(String(16), nullable=False)
    allow_delete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    created: Mapped[float] = mapped_column(nullable=False)
    revoked: Mapped[float | None] = mapped_column(Float, nullable=True)
