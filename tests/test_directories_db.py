import os
from datetime import date
import pytest
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.config import Settings
from app.db import build_engine
from app.models import MisBuilding, RoomSetting, MisRoom, SyncState, OrganizationBuilding, Organization, SyncRun
from integration.archimed.directories import DemoDirectories,sync_directories
from integration.archimed.sync import run_once
from test_auth_db import state,login

pytestmark=pytest.mark.skipif(os.getenv("RUN_AUTH_DB_TESTS")!="1",reason="Disposable PostgreSQL only")

class Missing:
    def fetch(self):
        b,r,s,d,l=DemoDirectories().fetch()
        return b[:1],r[:1],s,d,l

class Broken:
    def fetch(self): raise ConnectionError("synthetic")

def test_preserve_local_settings():
    engine=build_engine(Settings.from_env())
    try:
        assert sync_directories(engine,DemoDirectories())=="success"
        with Session(engine) as db:
            db.merge(RoomSetting(room_id=2,public_name="DEMO local"))
            db.commit()
            before=db.get(SyncState,"directories").last_success
            run=db.scalar(select(SyncRun).order_by(SyncRun.id.desc()))
            assert run.trigger=="dir_scheduled" and run.status=="success"
        assert sync_directories(engine,Broken())=="error"
        with Session(engine) as db:
            assert db.get(SyncState,"directories").last_success==before
            run=db.scalar(select(SyncRun).order_by(SyncRun.id.desc()))
            assert run.trigger=="dir_scheduled" and run.status=="error"
            assert db.get(MisBuilding,2).active
        assert sync_directories(engine,Missing())=="success"
        with Session(engine) as db:
            assert not db.get(MisBuilding,2).active
            assert not db.get(MisRoom,2).active
            assert db.get(RoomSetting,2).public_name=="DEMO local"
        assert sync_directories(engine,DemoDirectories())=="success"
    finally: engine.dispose()

def test_directory_scope(state):
    c,(a,b)=state
    engine=c.app.state.engine
    assert sync_directories(engine,DemoDirectories())=="success"
    assert run_once(engine,__import__("integration.archimed.source",fromlist=["DemoSource"]).DemoSource(),date(2026,12,7))=="success"
    with Session(engine) as db:
        db.merge(OrganizationBuilding(building_id=1,organization_id=a))
        db.merge(OrganizationBuilding(building_id=2,organization_id=b))
        db.commit()
    token=login(c,"demo-resp")
    response=c.get("/admin/directories")
    assert response.status_code==200
    assert "DEMO Корпус А" in response.text and "DEMO Корпус Б" not in response.text
    assert c.post("/admin/directories/rooms/2/name",data={"csrf":token,"name":"Forbidden"}).status_code==403
    assert c.post("/admin/directories/rooms/1/name",data={"csrf":token,"name":"DEMO 101"},follow_redirects=False).status_code==303
    assert c.post("/admin/directories/doctors/2/description",data={"csrf":token,"organization_id":a,"description":"Forbidden"}).status_code==403
    assert c.post("/admin/directories/doctors/1/description",data={"csrf":token,"organization_id":a,"description":"DEMO description"},follow_redirects=False).status_code==303
    assert c.post("/admin/directories/buildings/1/assign",data={"csrf":token,"organization_id":b}).status_code==403
