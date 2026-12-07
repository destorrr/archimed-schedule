from alembic import op
import sqlalchemy as sa
revision="0007_heartbeat"
down_revision="0006_display_logo"
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("display_heartbeats",sa.Column("display_id",sa.Integer(),sa.ForeignKey("displays.id",ondelete="CASCADE"),primary_key=True),sa.Column("last_seen",sa.DateTime(timezone=True),nullable=False))

def downgrade():
    op.drop_table("display_heartbeats")
