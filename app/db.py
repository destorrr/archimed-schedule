from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.config import Settings


def build_engine(settings: Settings) -> Engine:
    return create_engine(
        settings.database_url, pool_pre_ping=True,
        pool_size=5, max_overflow=5, pool_timeout=5, hide_parameters=True,
        connect_args={"connect_timeout": 5, "options": "-c statement_timeout=5000"},
    )


def database_ready(engine: Engine) -> bool:
    """Check connectivity and existence of the initial migrated table."""
    from sqlalchemy.exc import SQLAlchemyError

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT key FROM system_settings LIMIT 1"))
        return True
    except SQLAlchemyError:
        # Never return or log driver exceptions containing connection details.
        return False


def enforce_mode(engine, settings):
    """Bind the database to a mode. Existing unmarked databases are DEMO only."""
    from sqlalchemy.orm import Session
    from sqlalchemy.dialects.postgresql import insert
    from app.models import SystemSetting, MisDoctor, MisSchedule, Organization, User, Display, SyncState, MisBuilding, MisRoom, MisSpecialty
    from sqlalchemy import select
    with Session(engine) as db:
        db.execute(text("SELECT pg_advisory_xact_lock(732003)"))
        row=db.get(SystemSetting,"deployment_mode")
        if row:
            if row.value!=settings.mode:
                raise RuntimeError("Режим базы не совпадает с APP_MODE")
            return
        if settings.mode=="PRODUCTION":
            for model in (MisDoctor,MisSchedule,Organization,User,Display,SyncState,MisBuilding,MisRoom,MisSpecialty):
                if db.scalar(select(model).limit(1)) is not None:
                    raise RuntimeError("Для PRODUCTION нужна новая пустая база")
        db.execute(insert(SystemSetting).values(key="deployment_mode",value=settings.mode))
        db.commit()
