"""DEMO synchronization worker. No live MIS connections."""
import argparse
import logging
import signal
import threading
from dataclasses import asdict
from datetime import datetime, timezone

from sqlalchemy import delete, insert, text, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.retention import cleanup
from app.db import build_engine, enforce_mode
from integration.archimed.runtime import sources
from integration.archimed.connection import MisConnectionError, warn_tls_mode
from app.models import MisSchedule, SyncRun, SyncState, SystemSetting, MisDoctor, MisRoom, MisBuilding
from integration.archimed.directories import DemoDirectories, sync_directories, due
from integration.archimed.source import DemoSource, clinic_today, validate, window

log = logging.getLogger(__name__)
LOCK_ID = 732001

def utcnow():
    return datetime.now(timezone.utc)

def run_once(engine, source, today=None, trigger="scheduled"):
    started = utcnow()
    start, end = window(today or clinic_today())
    log.info("Начало синхронизации расписания: trigger=%s", trigger)
    with Session(engine) as db:
        try:
            # One writer across the worker and manual requests; lock held through fetch.
            if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": LOCK_ID}):
                log.info("Синхронизация завершена: status=busy")
                return "busy"
            rows = list(source.fetch(start, end))
            validate(rows, start, end)
            # Do not publish unresolved or inactive directory references.
            doctors = set(db.scalars(select(MisDoctor.source_id).where(MisDoctor.active.is_(True))))
            rooms = set(db.scalars(select(MisRoom.source_id).join(MisBuilding, MisRoom.building_id == MisBuilding.source_id).where(MisRoom.active.is_(True), MisBuilding.active.is_(True))))
            if any(row.doctor_id not in doctors or row.room_id not in rooms for row in rows):
                raise ValueError("Unresolved directory reference")
            db.execute(delete(MisSchedule))
            if rows:
                db.execute(insert(MisSchedule), [asdict(row) for row in rows])
            finished = utcnow()
            values = dict(key="schedule", last_success=finished, start_date=start,
                          end_date=end, row_count=len(rows))
            stmt = pg_insert(SyncState).values(**values)
            db.execute(stmt.on_conflict_do_update(index_elements=["key"],
                       set_={k:v for k,v in values.items() if k != "key"}))
            db.add(SyncRun(started_at=started, finished_at=finished, status="success",
                           trigger=trigger, row_count=len(rows)))
            db.commit()
            log.info("Синхронизация завершена: status=success rows=%d duration_ms=%d", len(rows), int((utcnow()-started).total_seconds()*1000))
            return "success"
        except Exception as exc:
            db.rollback()
            # No exception text or source data in logs/journal.
            code = exc.code if isinstance(exc,MisConnectionError) else ("invalid_snapshot" if isinstance(exc, ValueError) else "sync_failed")
            if isinstance(exc,MisConnectionError):
                log.warning("%s",exc)
            log.warning("Синхронизация завершена: status=error code=%s duration_ms=%d", code, int((utcnow()-started).total_seconds()*1000))
            try:
                db.add(SyncRun(started_at=started, finished_at=utcnow(), status="error",
                               trigger=trigger, error_code=code))
                db.commit()
            except Exception:
                db.rollback()
                log.warning("Журнал синхронизации недоступен")
            return "error"

def interval(engine):
    with Session(engine) as db:
        setting = db.get(SystemSetting, "sync_interval_seconds")
        try:
            return max(15, min(3600, int(setting.value))) if setting else 60
        except ValueError:
            return 60

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--simulate-failure", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings=Settings.from_env()
    warn_tls_mode(settings.mis_tls_mode,demo=settings.mode=="DEMO")
    schedule_source,directory_source=sources(settings,args.simulate_failure)
    engine = build_engine(settings)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    failures = 0
    log.info("Воркер синхронизации запущен: mode=%s", settings.mode)
    try:
        enforce_mode(engine,settings)
        while not stop.is_set():
            try:
                if due(engine):
                    log.info("Начало синхронизации справочников")
                    directory_result = sync_directories(engine, directory_source, trigger="scheduled")
                    log.info("Синхронизация справочников завершена: status=%s", directory_result)
            except Exception:
                log.warning("Справочники недоступны")
            result = run_once(engine, schedule_source,
                              trigger="manual" if args.once else "scheduled")
            if args.once:
                return 0 if result == "success" else 1
            try:
                cleanup(engine)
            except Exception:
                log.warning("Очистка журналов не выполнена")
            failures = min(5, failures+1) if result == "error" else 0
            try:
                delay = interval(engine)
            except Exception:
                delay = 60
                log.warning("Интервал недоступен: используется 60 секунд")
            wait_seconds = min(3600, delay * 2**failures)
            log.info("Интервал синхронизации: seconds=%d next_delay=%d", delay, wait_seconds)
            stop.wait(wait_seconds)
    finally:
        engine.dispose()
        log.info("Воркер синхронизации остановлен")

if __name__ == "__main__":
    raise SystemExit(main())
