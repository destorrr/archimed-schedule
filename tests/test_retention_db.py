import os
from datetime import datetime,timezone,timedelta
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import SyncRun,SyncState,SystemSetting
from app.retention import cleanup,settings
from test_auth_db import state,login

pytestmark=pytest.mark.skipif(os.getenv("RUN_AUTH_DB_TESTS")!="1",reason="Disposable PostgreSQL only")

def test_retention_and_permissions(state):
    c,_=state
    engine=c.app.state.engine
    now=datetime.now(timezone.utc)
    with Session(engine) as db:
        for age,status in [(31,"success"),(31,"error"),(91,"error"),(1,"success")]:
            db.add(SyncRun(started_at=now-timedelta(days=age),finished_at=now-timedelta(days=age),status=status,trigger="retention_test"))
        db.commit()
    assert cleanup(engine,now,force=True)
    with Session(engine) as db:
        runs=db.scalars(select(SyncRun).where(SyncRun.trigger=="retention_test")).all()
        assert len(runs)==2
        assert {r.status for r in runs}=={"success","error"}
        assert settings(db)["errors"]==90
    assert not cleanup(engine,now)
    token=login(c,"demo-resp")
    data={"csrf":token,"sync":10,"errors":20,"audit_days":100,"heartbeat":3}
    assert c.post("/admin/sync/retention",data=data).status_code==403
    c.post("/admin/logout",data={"csrf":token},follow_redirects=False)
    token=login(c,"demo-admin")
    assert c.post("/admin/sync/retention",data={**data,"csrf":token,"sync":0}).status_code==422
    assert c.post("/admin/sync/retention",data={**data,"csrf":token},follow_redirects=False).status_code==303
    with Session(engine) as db:
        assert settings(db)=={"sync":10,"errors":20,"audit":100,"heartbeat":3}
