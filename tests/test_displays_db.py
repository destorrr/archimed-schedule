import os,json
import pytest
from sqlalchemy.orm import Session
from app.models import Display,OrganizationBuilding,DisplayTemplate
from integration.archimed.directories import DemoDirectories,sync_directories
from test_auth_db import state,login

pytestmark=pytest.mark.skipif(os.getenv("RUN_AUTH_DB_TESTS")!="1",reason="Disposable PostgreSQL only")

def test_display_scope_copy_and_public(state):
    c,(a,b)=state
    engine=c.app.state.engine
    assert sync_directories(engine,DemoDirectories())=="success"
    with Session(engine) as db:
        db.add_all([OrganizationBuilding(building_id=1,organization_id=a),OrganizationBuilding(building_id=2,organization_id=b)])
        foreign=Display(organization_id=b,name="DEMO foreign",slug="foreign-board",enabled=False,style={},filters={})
        t=DisplayTemplate(organization_id=b,name="DEMO foreign template",style={})
        db.add_all([foreign,t])
        db.flush()
        foreign_id,tid=foreign.id,t.id
        db.commit()
    token=login(c,"demo-resp")
    assert c.get(f"/admin/organizations/{b}/displays").status_code==403
    assert c.get(f"/admin/displays/{foreign_id}/preview").status_code==403
    assert c.post(f"/admin/displays/{foreign_id}/copy",data={"csrf":token,"slug":"bad-copy"}).status_code==403
    r=c.post(f"/admin/organizations/{a}/displays",data={"csrf":token,"name":"DEMO board","slug":"demo-board"},follow_redirects=False)
    assert r.status_code==303
    path=r.headers["location"]
    data={"csrf":token,"name":"DEMO board","slug":"demo-board","style_json":"{}","filters_json":json.dumps({"buildings":[1],"rooms":[1]})}
    assert c.post(path,data={**data,"template_id":str(tid)}).status_code==403
    assert c.post(path,data={**data,"filters_json":json.dumps({"buildings":[2]})}).status_code==403
    assert c.post(path,data={**data,"filters_json":json.dumps({"buildings":[1],"rooms":[2]})}).status_code==403
    assert c.post(path,data=data,follow_redirects=False).status_code==303
    assert c.get(path+"/preview").status_code==200
    assert "временно недоступно" in c.get("/display/demo-board").text
    assert c.post(path+"/toggle",data={"csrf":token},follow_redirects=False).status_code==303
    assert "Расписание врачей" in c.get("/display/demo-board").text
    assert c.post(path+"/copy",data={"csrf":token,"slug":"demo-copy"},follow_redirects=False).status_code==303
    assert "временно недоступно" in c.get("/display/demo-copy").text
