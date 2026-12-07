"""Stage 1 process scaffold. No MIS connection or fabricated sync results."""
import logging
import signal
import threading

from app.config import Settings
from app.db import build_engine, database_ready

log = logging.getLogger(__name__)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    engine = build_engine(Settings.from_env())
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    log.info("DEMO: каркас сервиса синхронизации, импорт ещё не реализован")
    try:
        while not stop.is_set():
            if not database_ready(engine):
                log.warning("Локальная БД недоступна")
            stop.wait(60)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
