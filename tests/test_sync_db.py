import os
from datetime import date
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import Settings
from app.db import build_engine
from app.models import MisSchedule, SyncState, SyncRun
from integration.archimed.source import DemoSource
from integration.archimed.sync import run_once

pytestmark=pytest.mark.skipif(os.getenv("RUN_AUTH_DB_TESTS")!="1",reason="Disposable PostgreSQL only")

class Empty:
    def fetch(self,*args): return []

class Partial:
    def fetch(self,*args):
        yield DemoSource().fetch(*args)[0]
        raise ConnectionError("synthetic secret")

def test_atomic_replace_and_failure(caplog):
    import logging
    caplog.set_level(logging.INFO, logger="integration.archimed.sync")
    engine=build_engine(Settings.from_env())
    today=date(2026,12,7)
    try:
        from integration.archimed.directories import DemoDirectories, sync_directories
        assert sync_directories(engine, DemoDirectories()) == "success"
        assert run_once(engine,DemoSource(),today)=="success"
        with Session(engine) as db:
            before=db.get(SyncState,"schedule").last_success
            count=db.get(SyncState,"schedule").row_count
            assert count>0
        assert run_once(engine,Partial(),today)=="error"
        assert "Начало синхронизации расписания" in caplog.text
        assert "status=success" in caplog.text
        assert "status=error code=sync_failed" in caplog.text
        assert "synthetic secret" not in caplog.text
        with Session(engine) as db:
            assert db.get(SyncState,"schedule").last_success==before
            assert len(db.scalars(select(MisSchedule)).all())==count
            assert db.scalar(select(SyncRun).order_by(SyncRun.id.desc())).error_code=="sync_failed"
        assert run_once(engine,Empty(),today)=="success"
        with Session(engine) as db:
            assert db.get(SyncState,"schedule").row_count==0
            assert db.scalars(select(MisSchedule)).all()==[]
    finally:
        engine.dispose()
