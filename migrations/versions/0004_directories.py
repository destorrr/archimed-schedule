"""Imported directories and independent local presentation settings."""
from alembic import op
import sqlalchemy as sa

revision = "0004_directories"
down_revision = "0003_schedule_sync"
branch_labels = None
depends_on = None

def source_id():
    return sa.Column("source_id", sa.BigInteger(), primary_key=True, autoincrement=False)

def active():
    return sa.Column("active", sa.Boolean(), nullable=False)

def upgrade():
    op.create_table("mis_buildings", source_id(), sa.Column("name", sa.Text(), nullable=False), active())
    op.create_table("mis_specialties", source_id(), sa.Column("name", sa.Text(), nullable=False), active())
    op.create_table("mis_rooms", source_id(),
        sa.Column("building_id", sa.BigInteger(), sa.ForeignKey("mis_buildings.source_id")),
        sa.Column("number", sa.Text(), nullable=False), sa.Column("name", sa.Text(), nullable=False), active())
    op.create_index("ix_mis_rooms_building_id", "mis_rooms", ["building_id"])
    op.create_table("mis_doctors", source_id(), sa.Column("fullname", sa.Text(), nullable=False),
        sa.Column("primary_specialty_id", sa.BigInteger(), sa.ForeignKey("mis_specialties.source_id")),
        sa.Column("is_reception", sa.Boolean(), nullable=False), active())
    op.create_table("mis_doctor_specialties",
        sa.Column("doctor_id", sa.BigInteger(), sa.ForeignKey("mis_doctors.source_id"), primary_key=True),
        sa.Column("specialty_id", sa.BigInteger(), sa.ForeignKey("mis_specialties.source_id"), primary_key=True),
        active(), sa.Column("is_primary", sa.Boolean(), nullable=False))
    op.create_table("organization_buildings",
        sa.Column("building_id", sa.BigInteger(), sa.ForeignKey("mis_buildings.source_id"), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False))
    op.create_index("ix_organization_buildings_organization_id", "organization_buildings", ["organization_id"])
    for table, field, target in (("building_settings","building_id","mis_buildings.source_id"),("room_settings","room_id","mis_rooms.source_id")):
        op.create_table(table, sa.Column(field, sa.BigInteger(), sa.ForeignKey(target), primary_key=True),
            sa.Column("public_name", sa.String(200), nullable=False))
    op.create_table("doctor_settings",
        sa.Column("doctor_id", sa.BigInteger(), sa.ForeignKey("mis_doctors.source_id"), primary_key=True),
        sa.Column("description", sa.String(300)), sa.Column("degree", sa.String(100)))
    op.create_table("organization_doctor_settings",
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), primary_key=True),
        sa.Column("doctor_id", sa.BigInteger(), sa.ForeignKey("mis_doctors.source_id"), primary_key=True),
        sa.Column("description", sa.String(300)), sa.Column("degree", sa.String(100)))

def downgrade():
    for table in ("organization_doctor_settings","doctor_settings","room_settings","building_settings","organization_buildings","mis_doctor_specialties","mis_doctors","mis_rooms","mis_specialties","mis_buildings"):
        op.drop_table(table)
