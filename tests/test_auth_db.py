"""Real PostgreSQL integration tests, executed only in disposable CI stack."""
import os
import re
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session
from app.auth import hash_password
from app.config import Settings
from app.db import build_engine
from app.main import create_app
from app.models import User, Organization, AuthSession, LoginThrottle, AuditLog

pytestmark = pytest.mark.skipif(os.getenv("RUN_AUTH_DB_TESTS") != "1", reason="Requires disposable PostgreSQL")

@pytest.fixture
def state():
    settings = Settings.from_env()
    engine = build_engine(settings)
    with Session(engine) as db:
        from app.models import OrganizationBuilding, OrganizationDoctorSetting
        from app.models import Display, DisplayTemplate
        for model in (AuditLog, AuthSession, LoginThrottle, Display, DisplayTemplate, OrganizationDoctorSetting, OrganizationBuilding, User, Organization):
            db.execute(delete(model))
        a, b = Organization(name="DEMO A", active=True), Organization(name="DEMO B", active=True)
        db.add_all([a,b])
        db.flush()
        ids = (a.id,b.id)
        db.add_all([User(login="demo-admin", password_hash=hash_password("synthetic-test-password"), role="admin", active=True),
                    User(login="demo-resp", password_hash=hash_password("synthetic-test-password"), role="responsible", organization_id=a.id, active=True)])
        db.commit()
    engine.dispose()
    with TestClient(create_app(settings), base_url="https://testserver") as c:
        yield c, ids

def csrf(response):
    return re.search(r'name="csrf" value="([^"]+)"', response.text).group(1)

def login(client, name):
    token = csrf(client.get("/admin/login"))
    r = client.post("/admin/login", data={"login":name,"password":"synthetic-test-password","csrf":token}, follow_redirects=False)
    assert r.status_code == 303
    return csrf(client.get("/admin"))

def test_responsible_isolation(state):
    c,(a,b)=state
    token=login(c,"demo-resp")
    assert c.get(f"/admin/organizations/{a}").status_code==200
    assert c.get(f"/admin/organizations/{b}").status_code==403
    assert c.post("/admin/organizations",data={"name":"Forbidden","csrf":token}).status_code==403
    assert c.post("/admin/logout",data={"csrf":"bad"}).status_code==403
    assert c.post("/admin/logout",data={"csrf":token},follow_redirects=False).status_code==303
    assert c.get(f"/admin/organizations/{a}").status_code==401

def test_admin_create_and_csrf(state):
    c,_=state
    token=login(c,"demo-admin")
    assert c.post("/admin/organizations",data={"name":"DEMO C","csrf":"bad"}).status_code==403
    assert c.post("/admin/organizations",data={"name":"DEMO C","csrf":token},follow_redirects=False).status_code==303
    assert "DEMO C" in c.get("/admin").text

def test_rate_limit(state):
    c,_=state
    token=csrf(c.get("/admin/login"))
    for _ in range(5):
        assert c.post("/admin/login",data={"login":"demo-admin","password":"wrong","csrf":token}).status_code==401
    assert c.post("/admin/login",data={"login":"demo-admin","password":"wrong","csrf":token}).status_code==429


def test_four_character_password(state):
    c,(a,_)=state
    token=login(c,"demo-admin")
    data={"login":"demo-short","password":"abcd","role":"responsible","organization_id":str(a),"csrf":token}
    assert c.post("/admin/users",data={**data,"password":"abc"},follow_redirects=False).status_code==422
    assert c.post("/admin/users",data=data,follow_redirects=False).status_code==303


def test_reassign_responsible(state):
    c,(a,b)=state
    token=login(c,"demo-resp")
    with Session(c.app.state.engine) as db:
        from sqlalchemy import select
        uid=db.scalar(select(User.id).where(User.login=="demo-resp"))
    path=f"/admin/users/{uid}/organization"
    assert c.post(path,data={"organization_id":b,"csrf":token}).status_code==403
    c.post("/admin/logout",data={"csrf":token},follow_redirects=False)
    admin_token=login(c,"demo-admin")
    assert c.post(path,data={"organization_id":b,"csrf":"bad"}).status_code==403
    # A separate browser has a live responsible session during reassignment.
    with TestClient(c.app,base_url="https://testserver") as other:
        # Reset only the synthetic login limiter to avoid coupling to prior logins.
        with Session(c.app.state.engine) as db:
            db.execute(delete(LoginThrottle))
            db.commit()
        login(other,"demo-resp")
        assert c.post(path,data={"organization_id":b,"csrf":admin_token},follow_redirects=False).status_code==303
        assert other.get(f"/admin/organizations/{a}").status_code==401
        login(other,"demo-resp")
        assert other.get(f"/admin/organizations/{a}").status_code==403
        assert other.get(f"/admin/organizations/{b}").status_code==200


def test_organization_activity(state):
    from app.models import Display
    c,(a,b)=state
    with Session(c.app.state.engine) as db:
        db.add(Display(organization_id=a,name="DEMO A TV",slug="demo-active-a",enabled=True,style={},filters={}))
        db.add(Display(organization_id=b,name="DEMO B TV",slug="demo-active-b",enabled=True,style={},filters={}))
        db.commit()
    token=login(c,"demo-resp")
    path=f"/admin/organizations/{a}/active"
    assert c.post(path,data={"active":"false","csrf":token}).status_code==403
    with TestClient(c.app,base_url="https://testserver") as admin:
        admin_token=login(admin,"demo-admin")
        assert admin.post(path,data={"active":"false","csrf":"bad"}).status_code==403
        assert admin.post(path,data={"active":"false","csrf":admin_token},follow_redirects=False).status_code==303
        assert c.get(f"/admin/organizations/{a}").status_code==401
        assert not c.get("/api/displays/demo-active-a/snapshot").json()["enabled"]
        assert c.get("/api/displays/demo-active-b/snapshot").json()["enabled"]
        assert "Отключена" in admin.get("/admin").text
        assert admin.post(path,data={"active":"true","csrf":admin_token},follow_redirects=False).status_code==303
        assert c.get("/api/displays/demo-active-a/snapshot").json()["enabled"]
        assert c.get(f"/admin/organizations/{a}").status_code==401
        login(c,"demo-resp")
        assert c.get(f"/admin/organizations/{a}").status_code==200
