"""Add versioned Docker Code environments."""
import sqlalchemy as sa
from alembic import op

revision = "0076_code_environments"
down_revision = "0075_dataset_relations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "code_environments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("packages", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created", sa.Float(), nullable=False),
        sa.Column("image", sa.String(71)),
        sa.Column("error", sa.Text()),
        sa.UniqueConstraint("language", "name", "version", name="uq_code_environment_version"),
    )
    building = sa.column("status") == "building"
    op.create_index(
        "uq_code_environment_building", "code_environments", ["status"], unique=True,
        sqlite_where=building, postgresql_where=building,
    )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # Start the transaction before DDL so a later downgrade guard can roll this back.
        bind.execute(sa.delete(sa.table("code_environments")).where(sa.false()))
    op.drop_table("code_environments")
