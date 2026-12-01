"""Add workflow read grants for private Storage collections."""
import sqlalchemy as sa
from alembic import op

revision = "0078_storage_workflow_grants"
down_revision = "0077_storage_library"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "storage_workflow_grants",
        sa.Column("collection_id", sa.String(), sa.ForeignKey("storage_collections.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("workflow_id", sa.String(), sa.ForeignKey("workflows.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created", sa.Float(), nullable=False),
    )
    op.create_index("ix_storage_grants_workflow", "storage_workflow_grants", ["workflow_id"])


def downgrade():
    bind = op.get_bind()
    grants = sa.table("storage_workflow_grants")
    if bind.scalar(sa.select(sa.literal(1)).select_from(grants).limit(1)):
        raise RuntimeError("Revoke Storage workflow grants before downgrading.")
    if bind.dialect.name == "sqlite":
        # Start the transaction before DDL so a later downgrade guard can roll this back.
        bind.execute(sa.delete(grants).where(sa.false()))
    op.drop_index("ix_storage_grants_workflow", table_name="storage_workflow_grants")
    op.drop_table("storage_workflow_grants")
