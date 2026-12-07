"""Bounded schedule snapshot and synchronization journal."""
from alembic import op
import sqlalchemy as sa

revision = "0003_schedule_sync"
down_revision = "0002_auth"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("mis_schedules",
        sa.Column("source_id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("doctor_id", sa.BigInteger(), nullable=False),
        sa.Column("room_id", sa.BigInteger(), nullable=False),
        sa.Column("shift_date", sa.Date(), nullable=False),
        sa.Column("start_minute", sa.Integer(), nullable=False),
        sa.Column("end_minute", sa.Integer(), nullable=False),
        sa.Column("day_type", sa.Integer(), nullable=False),
        sa.CheckConstraint("start_minute >= 0 AND end_minute <= 1440 AND start_minute < end_minute", name="ck_shift_minutes"))
    op.create_index("ix_mis_schedules_shift_date", "mis_schedules", ["shift_date"])
    op.create_table("sync_state",
        sa.Column("key", sa.String(50), primary_key=True),
        sa.Column("last_success", sa.DateTime(timezone=True), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False))
    op.create_table("sync_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("trigger", sa.String(20), nullable=False),
        sa.Column("row_count", sa.Integer()),
        sa.Column("error_code", sa.String(50)))

def downgrade():
    for table in ("sync_runs", "sync_state", "mis_schedules"):
        op.drop_table(table)
