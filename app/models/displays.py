from datetime import datetime
from sqlalchemy import Boolean, ForeignKey, Integer, String, LargeBinary, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.models import Base

class DisplayTemplate(Base):
    __tablename__ = "display_templates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    style: Mapped[dict] = mapped_column(JSONB)

class Display(Base):
    __tablename__ = "displays"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    template_id: Mapped[int | None] = mapped_column(ForeignKey("display_templates.id"))
    style: Mapped[dict] = mapped_column(JSONB)
    filters: Mapped[dict] = mapped_column(JSONB)
    logo: Mapped[bytes | None] = mapped_column(LargeBinary)

class DisplayHeartbeat(Base):
    __tablename__ = "display_heartbeats"
    display_id: Mapped[int] = mapped_column(ForeignKey("displays.id",ondelete="CASCADE"),primary_key=True)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
