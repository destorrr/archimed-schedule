"""Organization-scoped display configuration."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_displays"
down_revision = "0004_directories"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("display_templates",
        sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("organization_id",sa.Integer(),sa.ForeignKey("organizations.id"),nullable=False),
        sa.Column("name",sa.String(200),nullable=False),
        sa.Column("style",JSONB(),nullable=False))
    op.create_index("ix_display_templates_organization_id","display_templates",["organization_id"])
    op.create_table("displays",
        sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("organization_id",sa.Integer(),sa.ForeignKey("organizations.id"),nullable=False),
        sa.Column("slug",sa.String(100),unique=True,nullable=False),
        sa.Column("name",sa.String(200),nullable=False),
        sa.Column("enabled",sa.Boolean(),nullable=False),
        sa.Column("template_id",sa.Integer(),sa.ForeignKey("display_templates.id")),
        sa.Column("style",JSONB(),nullable=False),
        sa.Column("filters",JSONB(),nullable=False))
    op.create_index("ix_displays_organization_id","displays",["organization_id"])

def downgrade():
    op.drop_table("displays")
    op.drop_table("display_templates")
