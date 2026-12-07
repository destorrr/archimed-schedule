"""Select sources explicitly. Never fall back to DEMO in PRODUCTION."""
from integration.archimed.connection import MisConnection
from integration.archimed.source import ArchimedSource,DemoSource
from integration.archimed.directories import ArchimedDirectories,DemoDirectories

def sources(settings,simulate_failure=False):
    if settings.mode=="DEMO":
        return DemoSource(simulate_failure),DemoDirectories()
    if not settings.production_approved or simulate_failure:
        raise ValueError("Режим PRODUCTION не разрешён или запрошена имитация")
    config=MisConnection.from_env()
    return ArchimedSource(config.connect),ArchimedDirectories(config.connect)
