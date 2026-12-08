"""Add OAuth 2.1 client registrations, authorization codes, and tokens for Studio MCP."""
import sqlalchemy as sa
from alembic import op

revision = "0079_mcp_oauth"
down_revision = "0078_storage_workflow_grants"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "oauth_clients",
        sa.Column("client_id", sa.Text(), primary_key=True),
        sa.Column("client_name", sa.Text(), nullable=False),
        sa.Column("redirect_uris", sa.Text(), nullable=False),
        sa.Column("client_secret_hash", sa.Text(), nullable=True),
        sa.Column("token_endpoint_auth_method", sa.Text(), nullable=False),
        sa.Column("created", sa.Float(), nullable=False),
    )
    op.create_table(
        "oauth_codes",
        sa.Column("code_hash", sa.Text(), primary_key=True),
        sa.Column("client_id", sa.Text(), sa.ForeignKey("oauth_clients.client_id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("code_challenge", sa.Text(), nullable=False),
        sa.Column("code_challenge_method", sa.Text(), nullable=False),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("expires", sa.Float(), nullable=False),
        sa.Column("used", sa.Float(), nullable=True),
        sa.Column("created", sa.Float(), nullable=False),
    )
    op.create_index("ix_oauth_codes_user", "oauth_codes", ["user_id"])
    op.create_index("ix_oauth_codes_expires", "oauth_codes", ["expires"])
    op.create_table(
        "oauth_tokens",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("client_id", sa.Text(), sa.ForeignKey("oauth_clients.client_id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("access_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("refresh_hash", sa.Text(), nullable=True, unique=True),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("access_expires", sa.Float(), nullable=False),
        sa.Column("refresh_expires", sa.Float(), nullable=False),
        sa.Column("created", sa.Float(), nullable=False),
        sa.Column("last_used", sa.Float(), nullable=True),
        sa.Column("revoked", sa.Float(), nullable=True),
    )
    op.create_index("ix_oauth_tokens_user", "oauth_tokens", ["user_id"])
    op.create_index("ix_oauth_tokens_client", "oauth_tokens", ["client_id"])


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # Start the transaction before DDL so a later downgrade guard can roll this back.
        bind.execute(sa.delete(sa.table("oauth_tokens")).where(sa.false()))
    op.drop_index("ix_oauth_tokens_client", table_name="oauth_tokens")
    op.drop_index("ix_oauth_tokens_user", table_name="oauth_tokens")
    op.drop_table("oauth_tokens")
    op.drop_index("ix_oauth_codes_expires", table_name="oauth_codes")
    op.drop_index("ix_oauth_codes_user", table_name="oauth_codes")
    op.drop_table("oauth_codes")
    op.drop_table("oauth_clients")
