"""Mode isolation against disposable PostgreSQL; never contact the MIS."""
import os
from dataclasses import replace
import pytest
from sqlalchemy.orm import Session
from app.config import Settings
from app.db import enforce_mode
from app.models import SystemSetting
from test_auth_db import state,login

pytestmark=pytest.mark.skipif(os.getenv("RUN_AUTH_DB_TESTS")!="1",reason="Disposable PostgreSQL only")

def test_mode_marker_and_admin_gate(state):
    c,_=state
    engine=c.app.state.engine
    demo=Settings.from_env()
    production=replace(demo,mode="PRODUCTION",production_approved=True,db_name="schedule_production")
    enforce_mode(engine,demo)
    with pytest.raises(RuntimeError,match="Режим базы"):
        enforce_mode(engine,production)
    with Session(engine) as db:
        assert db.get(SystemSetting,"deployment_mode").value=="DEMO"
    token=login(c,"demo-admin")
    assert c.post("/admin/sync/check-mis",data={"csrf":token}).status_code==403

def test_unmarked_nonempty_database_rejected(state):
    c,_=state
    engine=c.app.state.engine
    demo=Settings.from_env()
    production=replace(demo,mode="PRODUCTION",production_approved=True,db_name="schedule_production")
    with Session(engine) as db:
        db.delete(db.get(SystemSetting,"deployment_mode"))
        db.commit()
    try:
        with pytest.raises(RuntimeError,match="пустая база"):
            enforce_mode(engine,production)
        with Session(engine) as db:
            assert db.get(SystemSetting,"deployment_mode") is None
    finally:
        enforce_mode(engine,demo)
