"""Select sources explicitly. Never fall back to DEMO in PRODUCTION."""
from integration.archimed.connection import MisConnection
from integration.archimed.source import ArchimedSource,DemoSource
from integration.archimed.directories import ArchimedDirectories,DemoDirectories

def sources(settings,simulate_failure=False):
    if settings.mode=="DEMO":
        return DemoSource(simulate_failure),DemoDirectories()
    if not settings.production_approved or simulate_failure:
        raise ValueError("Режим PRODUCTION не разрешён или запрошена имитация")
    config=MisConnection.from_env(tls_mode=settings.mis_tls_mode)
    verify_driver()
    return ArchimedSource(config.connect),ArchimedDirectories(config.connect)


def verify_driver():
    """Fail before opening PostgreSQL or attempting a live MIS connection."""
    try:
        import pyodbc
        if "ODBC Driver 18 for SQL Server" not in pyodbc.drivers():
            raise RuntimeError("Driver unavailable")
    except Exception:
        raise ValueError("Для PRODUCTION требуется образ с Microsoft ODBC Driver 18") from None
