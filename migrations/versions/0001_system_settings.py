"""Initial local non-secret settings table."""
from alembic import op
import sqlalchemy as sa

revision = "0001_system_settings"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
    )


def downgrade():
    op.drop_table("system_settings")
