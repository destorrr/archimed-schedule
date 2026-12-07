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
