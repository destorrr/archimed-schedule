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
    assert c.get(f"/admin/displays/{did}/preview").status_code==200
    with Session(engine) as db: assert db.get(DisplayHeartbeat,did) is None
    url="/api/displays/demo-tv"
    first=c.get(url+"/snapshot").json()
    assert first["enabled"] and first["style"]["rows"]==9
    assert all("doctor_id" not in row for row in first["data"]["rows"])
    assert c.post(url+"/heartbeat").status_code==204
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
