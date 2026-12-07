"""Acceptance checks on disposable PostgreSQL only."""
import os
from datetime import date
import pytest
from sqlalchemy.orm import Session
from app.models import Display,OrganizationBuilding,DisplayHeartbeat
from app.display_snapshot import snapshot
from integration.archimed.source import DemoSource
from integration.archimed.directories import DemoDirectories,sync_directories
from integration.archimed.sync import run_once
from test_auth_db import state,login

pytestmark=pytest.mark.skipif(os.getenv("RUN_AUTH_DB_TESTS")!="1",reason="Disposable PostgreSQL only")

def test_periods_and_projection(state):
    c,(a,b)=state
    engine=c.app.state.engine
    today=date(2026,12,7)
    assert sync_directories(engine,DemoDirectories())=="success"
    assert run_once(engine,DemoSource(),today)== "success"
    with Session(engine) as db:
        db.add_all([OrganizationBuilding(building_id=1,organization_id=a),OrganizationBuilding(building_id=2,organization_id=a)])
        db.commit()
        d=Display(organization_id=a,name="DEMO",slug="demo-projection",enabled=True,style={},filters={"buildings":[1,2],"rooms":[1,2]})
        data=snapshot(db,d,today)
        assert len(data["days"])==7 and len(data["rows"])==2
        assert data["rows"][0]["cells"][0]==["08:00–12:00","13:00–16:00"]
        assert data["rows"][0]["cells"][5]==[]
        for row in data["rows"]:
            assert set(row)=={"doctor","room","building","specialty","degree","cells"}
        d.filters={"buildings":[1,2],"rooms":[1,2],"mode":"today","online":True}
        assert len(snapshot(db,d,today)["rows"])==3
        assert len(snapshot(db,d,today)["days"])==1
        d.filters={"buildings":[1,2],"rooms":[1,2],"mode":"next7","days":[0,2,4],"selection":"manual","doctors":[2]}
        data=snapshot(db,d,today)
        assert len(data["days"])==3 and len(data["rows"])==1
        d.filters={"buildings":[1,2],"rooms":[1,2],"selection":"auto","doctors":[1]}
        assert len(snapshot(db,d,today)["rows"])==1
        d.filters={"buildings":[1,2],"rooms":[1,2],"sort":"manual","order":[2,1]}
        assert snapshot(db,d,today)["rows"][0]["doctor"]=="DEMO Врач Второй"

def test_security_response_and_session(state):
    c,(a,b)=state
    r=c.get("/admin",follow_redirects=False)
    assert r.status_code==303 and r.headers["location"]=="/admin/login"
    assert c.get(f"/admin/organizations/{a}").status_code==401
    token=login(c,"demo-admin")
    secret="SYNTHETIC-NOT-FOR-RESPONSE"
    r=c.post("/admin/users",data={"password":secret,"csrf":token})
    assert r.status_code==422 and secret not in r.text
    assert r.headers["cache-control"]=="no-store"
    assert r.headers["x-content-type-options"]=="nosniff"
    assert r.headers["x-frame-options"]=="DENY"
    assert c.post("/admin/organizations",data={"name":"DEMO","csrf":"кириллица"}).status_code==403
    r=c.get("/admin")
    assert "password_hash" not in r.text
    assert c.get("http://testserver/admin").status_code==403
    assert c.post("/admin/logout",data={"csrf":token},follow_redirects=False).status_code==303
    r=c.get("/admin",follow_redirects=False)
    assert r.status_code==303 and r.headers["location"]=="/admin/login"
    assert c.get(f"/admin/organizations/{a}").status_code==401


def test_manual_order_same_doctor_multiple_rooms(state):
    from app.models import MisSchedule
    c,(a,b)=state
    engine=c.app.state.engine
    today=date(2026,12,7)
    assert sync_directories(engine,DemoDirectories())=="success"
    assert run_once(engine,DemoSource(),today)=="success"
    with Session(engine) as db:
        db.add_all([OrganizationBuilding(building_id=1,organization_id=a),OrganizationBuilding(building_id=2,organization_id=a)])
        db.add(MisSchedule(source_id=999999,doctor_id=1,room_id=2,shift_date=today,start_minute=600,end_minute=660,day_type=0))
        db.commit()
        d=Display(organization_id=a,name="DEMO order",slug="demo-order",enabled=True,style={},filters={"buildings":[1,2],"rooms":[1,2],"sort":"manual","row_order":[[1,2],[2,2],[1,1]]})
        db.add(d);db.flush();did=d.id;db.commit()
        rows=snapshot(db,d,today)["rows"]
        assert [row["doctor"] for row in rows]==["DEMO Врач Первый","DEMO Врач Второй","DEMO Врач Первый"]
        assert rows[0]["room"]!=rows[2]["room"]
        assert all("doctor_id" not in row and "room_id" not in row for row in rows)
    token=login(c,"demo-resp")
    assert c.get(f"/admin/displays/{did}").status_code==200
    import json
    data={"csrf":token,"name":"DEMO order","slug":"demo-order","style_json":"{}","filters_json":json.dumps({"buildings":[1,2],"rooms":[1,2],"sort":"manual","row_order":[[2,1]]})}
    assert c.post(f"/admin/displays/{did}",data=data,follow_redirects=False).status_code==403

    # A missing shift in the next snapshot must not block editing or copying.
    with Session(engine) as db:
        from sqlalchemy import delete
        db.execute(delete(MisSchedule).where(MisSchedule.source_id==999999))
        db.commit()
    data["filters_json"]=json.dumps({"buildings":[1,2],"rooms":[1,2],"sort":"manual","row_order":[[1,2],[2,2],[1,1]]})
    assert c.post(f"/admin/displays/{did}",data=data,follow_redirects=False).status_code==303
    assert c.post(f"/admin/displays/{did}/copy",data={"csrf":token,"slug":"demo-order-copy"},follow_redirects=False).status_code==303


def test_expanded_demo_fixture(state):
    from app.models import MisSchedule, SyncState, RoomSetting
    from sqlalchemy import delete
    c,(a,b)=state
    engine=c.app.state.engine
    today=date(2026,12,31)
    assert sync_directories(engine,DemoDirectories())=="success"
    assert run_once(engine,DemoSource(),today)=="success"
    with Session(engine) as db:
        db.add(OrganizationBuilding(building_id=1,organization_id=a))
        db.execute(delete(RoomSetting).where(RoomSetting.room_id.in_([1,3,4])))
        db.commit()
        d=Display(organization_id=a,name="DEMO expanded",slug="demo-expanded",enabled=True,style={},filters={"buildings":[1],"mode":"next7"})
        data=snapshot(db,d,today)
        assert len(data["rows"])==12
        assert [x["room"] for x in data["rows"]]==["2"]*6+["10"]*5+["101"]
        assert [x["label"] for x in data["days"]][:3]==["31.12","01.01","02.01"]
        row=next(x for x in data["rows"] if x["doctor"]=="DEMO Врач 04")
        assert row["cells"][0]==["12:00–13:00","16:00–17:00"]
        assert row["cells"][1]==row["cells"][0]
        assert row["cells"][2]==["09:00–12:00"]
        assert data["status"]=="ready"
        db.get(SyncState,"schedule").end_date=date(2027,1,2)
        db.commit()
        data=snapshot(db,d,today)
        assert data["status"]=="partial"
        assert [x["covered"] for x in data["days"]]==[True,True,True,False,False,False,False]
        assert all(not any(row["cells"][3:]) for row in data["rows"])
