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


def test_form_logo_preview(state):
    from io import BytesIO
    from PIL import Image
    from integration.archimed.source import DemoSource
    from integration.archimed.sync import run_once
    c,(a,b)=state
    engine=c.app.state.engine
    assert sync_directories(engine,DemoDirectories())=="success"
    assert run_once(engine,DemoSource())=="success"
    with Session(engine) as db:
        db.add_all([OrganizationBuilding(building_id=1,organization_id=a),OrganizationBuilding(building_id=2,organization_id=b)])
        db.commit()
    token=login(c,"demo-resp")
    r=c.post(f"/admin/organizations/{a}/displays",data={"csrf":token,"name":"DEMO visual","slug":"demo-visual"},follow_redirects=False)
    assert r.status_code==303
    path=r.headers["location"]
    assert c.get(path).status_code==200
    data={"csrf":token,"name":"DEMO visual","slug":"demo-visual","buildings":"1","rooms":"1","days":[str(i) for i in range(7)],"override_heading":"on","style_heading":"DEMO heading"}
    assert c.post(path+"/form",data=data,follow_redirects=False).status_code==303
    assert c.post(path+"/logo",data={"csrf":token},files={"file":("bad.svg",b"<svg/>","image/svg+xml")}).status_code==422
    out=BytesIO()
    Image.new("RGB",(20,20)).save(out,format="PNG")
    assert c.post(path+"/logo",data={"csrf":token},files={"file":("logo.png",out.getvalue(),"image/png")},follow_redirects=False).status_code==303
    assert c.get(path+"/logo").headers["content-type"]=="image/png"
    preview=c.get(path+"/preview")
    assert preview.status_code==200
    assert "DEMO heading" in preview.text and "DEMO Врач Первый" in preview.text
    assert "DEMO Врач Второй" not in preview.text
    assert c.get("/display/demo-visual/logo").status_code==404
    assert c.post(path+"/toggle",data={"csrf":token},follow_redirects=False).status_code==303
    assert c.get("/display/demo-visual/logo").status_code==200
    # Reassignment invalidates saved filters on every public read.
    with Session(engine) as db:
        db.get(OrganizationBuilding,1).organization_id=b
        db.commit()
    assert "DEMO Врач Первый" not in c.get("/display/demo-visual").text
    assert c.post(path+"/logo/remove",data={"csrf":token},follow_redirects=False).status_code==303
    assert c.get("/display/demo-visual/logo").status_code==404


def test_draft_preview_does_not_save(state):
    c,(a,b)=state
    engine=c.app.state.engine
    assert sync_directories(engine,DemoDirectories())=="success"
    with Session(engine) as db:
        db.add_all([OrganizationBuilding(building_id=1,organization_id=a),OrganizationBuilding(building_id=2,organization_id=b)])
        db.commit()
    token=login(c,"demo-resp")
    path=c.post(f"/admin/organizations/{a}/displays",data={"csrf":token,"name":"DEMO draft","slug":"draft-board"},follow_redirects=False).headers["location"]
    data={"csrf":token,"days":[str(i) for i in range(7)],"buildings":"1","override_heading":"on","style_heading":"DEMO unsaved"}
    response=c.post(path+"/preview-draft",data=data)
    assert response.status_code==200 and response.json()["style"]["heading"]=="DEMO unsaved"
    assert c.post(path+"/preview-draft",data={**data,"buildings":"2"}).status_code==403
    assert c.post(path+"/preview-draft",data={**data,"csrf":"bad"}).status_code==403
    with Session(engine) as db:
        d=db.get(Display,int(path.rsplit("/",1)[1]))
        assert d.style=={} and not d.enabled and d.filters["buildings"]==[]
    saved=c.get(path+"/preview")
    assert "DEMO unsaved" not in saved.text
    assert saved.headers["X-Frame-Options"]=="DENY"
    assert c.get(path+"/preview?embedded=true").headers["X-Frame-Options"]=="SAMEORIGIN"
    assert c.get(path).headers["X-Frame-Options"]=="DENY"


def test_draft_logo_saved_only_with_form(state):
    from io import BytesIO
    from PIL import Image
    c,(a,b)=state
    token=login(c,"demo-resp")
    path=c.post(f"/admin/organizations/{a}/displays",data={"csrf":token,"name":"DEMO logo","slug":"draft-logo"},follow_redirects=False).headers["location"]
    data={"csrf":token,"name":"DEMO logo","slug":"draft-logo","days":[str(i) for i in range(7)]}
    out=BytesIO()
    Image.new("RGB",(20,20)).save(out,format="PNG")
    files={"draft_logo":("logo.png",out.getvalue(),"image/png")}
    response=c.post(path+"/preview-draft",data=data,files=files)
    assert response.status_code==200 and response.json()["logo_url"].startswith("data:image/png;base64,")
    assert c.get(path+"/logo").status_code==404
    assert c.post(path+"/form",data=data,files=files,follow_redirects=False).status_code==303
    assert c.get(path+"/logo").status_code==200
    assert c.post(path+"/preview-draft",data={**data,"remove_logo":"on"}).json()["logo_url"] is None
    assert c.get(path+"/logo").status_code==200
    assert c.post(path+"/form",data={**data,"remove_logo":"on"},follow_redirects=False).status_code==303
    assert c.get(path+"/logo").status_code==404


def test_create_wizard_atomic_and_scoped(state):
    c,(a,b)=state
    token=login(c,"demo-resp")
    path=f"/admin/organizations/{a}/displays/new"
    foreign=f"/admin/organizations/{b}/displays/new"
    data={"csrf":token,"name":"DEMO wizard","slug":"wizard-board","days":[str(i) for i in range(7)],"override_heading":"on","style_heading":"DEMO draft"}
    assert c.get(path).status_code==200
    assert c.get(path+"/preview").status_code==200
    assert c.get(path+"/preview").headers["X-Frame-Options"]=="SAMEORIGIN"
    assert c.get(foreign+"/preview").status_code==403
    assert c.get(foreign).status_code==403
    assert c.post(foreign+"/preview-draft",data=data).status_code==403
    assert c.post(foreign+"/form",data=data).status_code==403
    assert c.post(path+"/preview-draft",data=data).json()["style"]["heading"]=="DEMO draft"
    from sqlalchemy import select
    with Session(c.app.state.engine) as db:
        assert db.scalar(select(Display).where(Display.slug=="wizard-board")) is None
    assert c.post(path+"/form",data={**data,"csrf":"bad"}).status_code==403
    response=c.post(path+"/form",data=data,follow_redirects=False)
    assert response.status_code==303
    with Session(c.app.state.engine) as db:
        d=db.scalar(select(Display).where(Display.slug=="wizard-board"))
        assert d and not d.enabled and d.style["heading"]=="DEMO draft"
    assert c.post(path+"/form",data=data).status_code==409
