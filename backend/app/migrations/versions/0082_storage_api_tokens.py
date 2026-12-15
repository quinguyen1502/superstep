"""Add scoped API tokens for public v1 Storage access."""
import sqlalchemy as sa
from alembic import op

revision = "0082_storage_api_tokens"
down_revision = "0081_storage_shares"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "storage_api_tokens",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("collection_id", sa.String(), sa.ForeignKey("storage_collections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("issuer_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("permission", sa.String(16), nullable=False),
        sa.Column("allow_delete", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("prefix", sa.String(16), nullable=False),
        sa.Column("created", sa.Float(), nullable=False),
        sa.Column("revoked", sa.Float(), nullable=True),
        sa.CheckConstraint("permission IN ('read', 'write', 'read_write')", name="ck_storage_tokens_permission"),
    )
    op.create_index("ix_storage_tokens_collection", "storage_api_tokens", ["collection_id"])


def downgrade():
    bind = op.get_bind()
    tokens = sa.table("storage_api_tokens")
    if bind.dialect.name == "sqlite":
        # Begin the transaction before DDL so later migration guards can roll this back.
        bind.execute(sa.delete(tokens).where(sa.false()))
    op.drop_index("ix_storage_tokens_collection", table_name="storage_api_tokens")
    op.drop_table("storage_api_tokens")
