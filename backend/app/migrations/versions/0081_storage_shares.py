"""Add public share links for Storage collections and individual files."""
import sqlalchemy as sa
from alembic import op

revision = "0081_storage_shares"
down_revision = "0080_storage_grant_permissions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "storage_shares",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("collection_id", sa.String(), sa.ForeignKey("storage_collections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_id", sa.String(), sa.ForeignKey("storage_files.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.Float(), nullable=True),
        sa.Column("created", sa.Float(), nullable=False),
        sa.Column("updated", sa.Float(), nullable=False),
        sa.Column("revoked", sa.Float(), nullable=True),
    )
    op.create_index("ix_storage_shares_collection", "storage_shares", ["collection_id", "revoked", "created"])
    op.create_index("ix_storage_shares_file", "storage_shares", ["file_id"])


def downgrade():
    bind = op.get_bind()
    shares = sa.table("storage_shares")
    if bind.dialect.name == "sqlite":
        # Begin the transaction before DDL so a later migration guard can roll this back.
        bind.execute(sa.delete(shares).where(sa.false()))
    op.drop_index("ix_storage_shares_file", table_name="storage_shares")
    op.drop_index("ix_storage_shares_collection", table_name="storage_shares")
    op.drop_table("storage_shares")
