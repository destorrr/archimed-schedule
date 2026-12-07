import os
import pytest
from sqlalchemy.orm import Session
from app.models import Display,DisplayHeartbeat,OrganizationBuilding
from integration.archimed.directories import DemoDirectories,sync_directories
from integration.archimed.source import DemoSource
from integration.archimed.sync import run_once
from test_auth_db import state,login

pytestmark=pytest.mark.skipif(os.getenv("RUN_AUTH_DB_TESTS")!="1",reason="Disposable PostgreSQL only")

def test_tv_api_heartbeat(state):
    c,(a,b)=state
    engine=c.app.state.engine
    assert sync_directories(engine,DemoDirectories())=="success"
    assert run_once(engine,DemoSource())=="success"
    with Session(engine) as db:
        db.add(OrganizationBuilding(building_id=1,organization_id=a))
        d=Display(organization_id=a,name="DEMO TV",slug="demo-tv",enabled=True,style={},filters={"buildings":[1]})
        db.add(d);db.flush();did=d.id;db.commit()
    token=login(c,"demo-resp")
    preview=c.get(f"/admin/displays/{did}/preview")
    assert preview.status_code==200 and 'data-preview="true"' in preview.text
    assert "/static/tv.js" in preview.text
    assert "Предпросмотр сохранённых настроек" in preview.text
    with Session(engine) as db: assert db.get(DisplayHeartbeat,did) is None
    url="/api/displays/demo-tv"
    first=c.get(url+"/snapshot").json()
    assert first["enabled"] and first["style"]["rows"]==9
    assert all("doctor_id" not in row for row in first["data"]["rows"])
    assert c.post(url+"/heartbeat").status_code==204
    assert "Получен недавний сигнал" in c.get(f"/admin/organizations/{a}/displays").text
    with Session(engine) as db:
        last=db.get(DisplayHeartbeat,did).last_seen
    assert c.post(url+"/heartbeat").status_code==204
    with Session(engine) as db:
        assert db.get(DisplayHeartbeat,did).last_seen==last
        db.get(Display,did).style={"heading":"DEMO Changed"};db.commit()
    second=c.get(url+"/snapshot").json()
    assert second["version"]!=first["version"]
    assert c.post(f"/admin/displays/{did}/toggle",data={"csrf":token},follow_redirects=False).status_code==303
    disabled=c.get(url+"/snapshot").json()
    assert set(disabled)=={"enabled","version"} and not disabled["enabled"]
    from datetime import datetime, timezone, timedelta
    with Session(engine) as db:
        old=datetime.now(timezone.utc)-timedelta(seconds=30)
        db.get(DisplayHeartbeat,did).last_seen=old
        db.commit()
    assert c.post(url+"/heartbeat").status_code==204
    with Session(engine) as db:
        assert db.get(DisplayHeartbeat,did).last_seen==old
    assert "Нет недавнего сигнала" in c.get(f"/admin/organizations/{a}/displays").text
    assert "Получен недавний сигнал" not in c.get(f"/admin/organizations/{a}/displays").text


def test_database_unavailable_shell(state,monkeypatch):
    from sqlalchemy.exc import OperationalError
    import app.display_routes as routes
    c,_=state
    def unavailable(*args):
        raise OperationalError("synthetic",{},Exception("synthetic"))
    monkeypatch.setattr(routes,"lookup",unavailable)
    r=c.get("/display/demo-tv")
    assert r.status_code==200 and '"unavailable": true' in r.text
    r=c.get("/api/displays/demo-tv/snapshot")
    assert r.status_code==503 and "synthetic" not in r.text
