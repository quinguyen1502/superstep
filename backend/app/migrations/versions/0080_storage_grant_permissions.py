"""Add workflow grant permission levels for private Storage collections."""
import sqlalchemy as sa
from alembic import op

revision = "0080_storage_grant_permissions"
down_revision = "0079_mcp_oauth"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("storage_workflow_grants") as batch_op:
        batch_op.add_column(sa.Column("permission", sa.String(16), nullable=False, server_default="read"))
        batch_op.create_check_constraint(
            "ck_storage_grants_permission",
            "permission IN ('read', 'write', 'read_write')",
        )


def downgrade():
    bind = op.get_bind()
    grants = sa.table("storage_workflow_grants", sa.column("permission", sa.String(16)))
    if bind.scalar(sa.select(sa.literal(1)).select_from(grants).where(grants.c.permission != "read").limit(1)):
        raise RuntimeError("Revoke or downgrade non-read Storage grants before downgrading.")
    if bind.dialect.name == "sqlite":
        bind.execute(sa.delete(grants).where(sa.false()))
    with op.batch_alter_table("storage_workflow_grants") as batch_op:
        batch_op.drop_constraint("ck_storage_grants_permission", type_="check")
        batch_op.drop_column("permission")
