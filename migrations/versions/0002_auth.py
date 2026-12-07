"""Local accounts, organizations, sessions and audit."""
from alembic import op
import sqlalchemy as sa

revision = "0002_auth"
down_revision = "0001_system_settings"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("organizations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False, unique=True),
        sa.Column("active", sa.Boolean, nullable=False))
    op.create_table("users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("login", sa.String(100), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id")),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.CheckConstraint("(role = 'admin' AND organization_id IS NULL) OR (role = 'responsible' AND organization_id IS NOT NULL)", name="ck_users_scope"))
    op.create_table("auth_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("csrf", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])
    op.create_table("login_throttle",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_login_throttle_expires_at", "login_throttle", ["expires_at"])
    op.create_table("audit_log",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id")),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("object_id", sa.Integer),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))

def downgrade():
    for table in ("audit_log", "login_throttle", "auth_sessions", "users", "organizations"):
        op.drop_table(table)
