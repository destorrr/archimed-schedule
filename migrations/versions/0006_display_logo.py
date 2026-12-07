"""Store sanitized display logos with local settings."""
from alembic import op
import sqlalchemy as sa
revision = "0006_display_logo"
down_revision = "0005_displays"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("displays",sa.Column("logo",sa.LargeBinary(),nullable=True))

def downgrade():
    op.drop_column("displays","logo")
