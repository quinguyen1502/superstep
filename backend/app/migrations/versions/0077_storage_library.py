"""Add private Storage collections and file metadata."""
import sqlalchemy as sa
from alembic import op

revision = "0077_storage_library"
down_revision = "0076_code_environments"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "storage_collections",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("owner_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("team_id", sa.String(), sa.ForeignKey("teams.id", ondelete="CASCADE")),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("name_key", sa.String(), nullable=False),
        sa.Column("created", sa.Float(), nullable=False),
        sa.CheckConstraint("(owner_id IS NULL) <> (team_id IS NULL)", name="ck_storage_collection_scope"),
        sa.UniqueConstraint("owner_id", "name_key", name="uq_storage_personal_name"),
        sa.UniqueConstraint("team_id", "name_key", name="uq_storage_team_name"),
    )
    op.create_table(
        "storage_files",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("collection_id", sa.String(), sa.ForeignKey("storage_collections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("uploaded_by", sa.String(), nullable=False),
        sa.Column("upload_key", sa.String()),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("name_key", sa.String(), nullable=False),
        sa.Column("content_type", sa.String(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("backend", sa.String(), nullable=False),
        sa.Column("location", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created", sa.Float(), nullable=False),
        sa.CheckConstraint("size >= 0", name="ck_storage_file_size"),
        sa.CheckConstraint("status IN ('pending', 'ready', 'deleting')", name="ck_storage_file_status"),
        sa.UniqueConstraint("collection_id", "uploaded_by", "upload_key", name="uq_storage_upload_key"),
    )
    op.create_index("ix_storage_files_collection", "storage_files", ["collection_id", "status", "created", "id"])
    op.create_index("ix_storage_files_cleanup", "storage_files", ["status", "created", "id"])


def downgrade():
    bind = op.get_bind()
    collections = sa.table("storage_collections")
    if bind.scalar(sa.select(sa.literal(1)).select_from(collections).limit(1)):
        raise RuntimeError("Remove empty Storage collections and back up file data before downgrading.")
    if bind.dialect.name == "sqlite":
        # Begin the transaction before DDL so earlier migration guards can roll this back.
        bind.execute(sa.delete(collections).where(sa.false()))
    op.drop_table("storage_files")
    op.drop_table("storage_collections")
