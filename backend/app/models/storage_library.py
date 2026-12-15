"""Private file collections and durable file publication state."""
from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base


class StorageCollection(Base):
    __tablename__ = "storage_collections"
    __table_args__ = (
        CheckConstraint("(owner_id IS NULL) <> (team_id IS NULL)", name="ck_storage_collection_scope"),
        UniqueConstraint("owner_id", "name_key", name="uq_storage_personal_name"),
        UniqueConstraint("team_id", "name_key", name="uq_storage_team_name"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    name: Mapped[str]
    name_key: Mapped[str]
    created: Mapped[float]


class StorageFile(Base):
    __tablename__ = "storage_files"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'ready', 'deleting')", name="ck_storage_file_status"),
        CheckConstraint("size >= 0", name="ck_storage_file_size"),
        UniqueConstraint("collection_id", "uploaded_by", "upload_key", name="uq_storage_upload_key"),
        Index("ix_storage_files_collection", "collection_id", "status", "created", "id"),
        Index("ix_storage_files_cleanup", "status", "created", "id"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    collection_id: Mapped[str] = mapped_column(ForeignKey("storage_collections.id", ondelete="CASCADE"))
    uploaded_by: Mapped[str]
    upload_key: Mapped[str | None]
    name: Mapped[str]
    name_key: Mapped[str]
    content_type: Mapped[str]
    size: Mapped[int] = mapped_column(BigInteger)
    digest: Mapped[str]
    backend: Mapped[str]
    location: Mapped[str]
    status: Mapped[str]
    created: Mapped[float]


class StorageWorkflowGrant(Base):
    __tablename__ = "storage_workflow_grants"
    __table_args__ = (
        CheckConstraint("permission IN ('read', 'write', 'read_write')", name="ck_storage_grants_permission"),
        Index("ix_storage_grants_workflow", "workflow_id"),
    )

    collection_id: Mapped[str] = mapped_column(ForeignKey("storage_collections.id", ondelete="CASCADE"), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("workflows.id", ondelete="CASCADE"), primary_key=True)
    permission: Mapped[str] = mapped_column(String(16), nullable=False, default="read", server_default="read")
    created: Mapped[float]
