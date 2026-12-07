from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.models import Base

class MisBuilding(Base):
    __tablename__ = "mis_buildings"
    source_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean)

class MisRoom(Base):
    __tablename__ = "mis_rooms"
    source_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    building_id: Mapped[int | None] = mapped_column(ForeignKey("mis_buildings.source_id"), index=True)
    number: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean)

class MisSpecialty(Base):
    __tablename__ = "mis_specialties"
    source_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean)

class MisDoctor(Base):
    __tablename__ = "mis_doctors"
    source_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    fullname: Mapped[str] = mapped_column(Text)
    primary_specialty_id: Mapped[int | None] = mapped_column(ForeignKey("mis_specialties.source_id"))
    is_reception: Mapped[bool] = mapped_column(Boolean)
    active: Mapped[bool] = mapped_column(Boolean)

class MisDoctorSpecialty(Base):
    __tablename__ = "mis_doctor_specialties"
    doctor_id: Mapped[int] = mapped_column(ForeignKey("mis_doctors.source_id"), primary_key=True)
    specialty_id: Mapped[int] = mapped_column(ForeignKey("mis_specialties.source_id"), primary_key=True)
    active: Mapped[bool] = mapped_column(Boolean)
    is_primary: Mapped[bool] = mapped_column(Boolean)

class OrganizationBuilding(Base):
    __tablename__ = "organization_buildings"
    building_id: Mapped[int] = mapped_column(ForeignKey("mis_buildings.source_id"), primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)

class BuildingSetting(Base):
    __tablename__ = "building_settings"
    building_id: Mapped[int] = mapped_column(ForeignKey("mis_buildings.source_id"), primary_key=True)
    public_name: Mapped[str] = mapped_column(String(200))

class RoomSetting(Base):
    __tablename__ = "room_settings"
    room_id: Mapped[int] = mapped_column(ForeignKey("mis_rooms.source_id"), primary_key=True)
    public_name: Mapped[str] = mapped_column(String(200))

class DoctorSetting(Base):
    __tablename__ = "doctor_settings"
    doctor_id: Mapped[int] = mapped_column(ForeignKey("mis_doctors.source_id"), primary_key=True)
    description: Mapped[str | None] = mapped_column(String(300))
    degree: Mapped[str | None] = mapped_column(String(100))

class OrganizationDoctorSetting(Base):
    __tablename__ = "organization_doctor_settings"
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("mis_doctors.source_id"), primary_key=True)
    description: Mapped[str | None] = mapped_column(String(300))
    degree: Mapped[str | None] = mapped_column(String(100))
