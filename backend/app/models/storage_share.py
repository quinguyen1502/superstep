from sqlalchemy import Float, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class StorageShare(Base):
    """Hashed read-only public share link for a Storage collection or a single file."""

    __tablename__ = "storage_shares"
    __table_args__ = (
        Index("ix_storage_shares_collection", "collection_id", "revoked", "created"),
        Index("ix_storage_shares_file", "file_id"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    collection_id: Mapped[str] = mapped_column(ForeignKey("storage_collections.id", ondelete="CASCADE"), nullable=False)
    file_id: Mapped[str | None] = mapped_column(ForeignKey("storage_files.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    created: Mapped[float] = mapped_column(nullable=False)
    updated: Mapped[float] = mapped_column(nullable=False)
    revoked: Mapped[float | None] = mapped_column(Float, nullable=True)
