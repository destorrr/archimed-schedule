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


def test_sliding_session_cookie(state):
    from datetime import timedelta
    from app.auth import digest, now
    c,(a,b)=state
    token=login(c,"demo-admin")
    raw=c.cookies.get("schedule_session")
    with Session(c.app.state.engine) as db:
        db.get(AuthSession,digest(raw)).expires_at=now()+timedelta(seconds=30)
        db.commit()
    response=c.get(f"/admin/organizations/{a}")
    assert response.status_code==200
    cookie=response.headers["set-cookie"]
    assert "Max-Age=1800" in cookie and "HttpOnly" in cookie and "Secure" in cookie and "SameSite=strict" in cookie
    assert c.cookies.get("schedule_session")==raw
    with Session(c.app.state.engine) as db:
        assert db.get(AuthSession,digest(raw)).expires_at>now()+timedelta(minutes=29)
    assert "set-cookie" not in c.get("/health/live").headers
    assert "set-cookie" not in c.post("/admin/organizations",data={"name":"DEMO forbidden","csrf":"bad"}).headers
    response=c.post("/admin/organizations",data={"name":"DEMO renewal","csrf":token},follow_redirects=False)
    assert response.status_code==303 and "Max-Age=1800" in response.headers["set-cookie"]
    with Session(c.app.state.engine) as db:
        db.get(AuthSession,digest(raw)).expires_at=now()-timedelta(seconds=1)
        db.commit()
    response=c.get(f"/admin/organizations/{a}")
    assert response.status_code==401 and "set-cookie" not in response.headers


def test_logout_does_not_renew_cookie(state):
    c,_=state
    token=login(c,"demo-admin")
    response=c.post("/admin/logout",data={"csrf":token},follow_redirects=False)
    assert response.status_code==303
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert "Max-Age=1800" not in response.headers["set-cookie"]


def test_admin_local_assets_and_status(state):
    c,_=state
    login(c,"demo-admin")
    response=c.get("/admin/sync",headers={"HX-Request":"true"})
    assert response.status_code==200
    assert 'id="sync-status"' in response.text
    assert 'id="mis-tls-mode"' in response.text and "шифрование сеанса не запрашивается" in response.text
    assert 'hx-select="#sync-status"' in response.text
    assert '/static/vendor/bootstrap.min.css' in response.text
    assert '/static/vendor/htmx.min.js' in response.text
    for path in ("bootstrap.min.css","htmx.min.js","bootstrap-LICENSE.txt","htmx-LICENSE.txt"):
        assert c.get("/static/vendor/"+path).status_code==200


def test_admin_activity_and_self_password_reset(state):
    from sqlalchemy import select
    c,(a,b)=state
    token=login(c,"demo-admin")
    with Session(c.app.state.engine) as db:
        own=db.scalar(select(User.id).where(User.login=="demo-admin"))
        db.add(User(login="demo-admin-two",password_hash=hash_password("synthetic-test-password"),role="admin",active=True))
        db.commit()
        second=db.scalar(select(User.id).where(User.login=="demo-admin-two"))
    assert c.post(f"/admin/users/{own}/toggle",data={"csrf":token,"active":"false"}).status_code==403
    with TestClient(c.app,base_url="https://testserver") as other:
        login(other,"demo-admin-two")
        path=f"/admin/users/{second}/toggle"
        assert c.post(path,data={"csrf":"bad","active":"false"}).status_code==403
        assert c.post(path,data={"csrf":token,"active":"false"},follow_redirects=False).status_code==303
        assert other.get(f"/admin/organizations/{a}").status_code==401
        assert c.post(path,data={"csrf":token,"active":"false"},follow_redirects=False).status_code==303
        assert c.post(path,data={"csrf":token,"active":"true"},follow_redirects=False).status_code==303
        assert other.get(f"/admin/organizations/{a}").status_code==401
        login(other,"demo-admin-two")
    response=c.post(f"/admin/users/{own}/password",data={"csrf":token,"password":"synthetic-new-password"},follow_redirects=False)
    assert response.status_code==303
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert c.get(f"/admin/organizations/{a}").status_code==401


@pytest.mark.parametrize("inactive_org",[False,True])
def test_invalid_existing_session_recovers_login(state,inactive_org):
    from sqlalchemy import select
    from app.auth import digest
    c,(a,b)=state
    login(c,"demo-resp")
    raw=c.cookies.get("schedule_session")
    with Session(c.app.state.engine) as db:
        if inactive_org:
            db.get(Organization,a).active=False
        else:
            db.scalar(select(User).where(User.login=="demo-resp")).active=False
        db.commit()
    response=c.get("/admin",follow_redirects=True)
    assert response.status_code==200
    assert response.url.path=="/admin/login"
    assert c.cookies.get("schedule_session")!=raw
    with Session(c.app.state.engine) as db:
        assert db.get(AuthSession,digest(raw)) is None
        assert db.get(AuthSession,digest(c.cookies.get("schedule_session"))).user_id is None


def test_reset_other_password_revokes_sessions(state):
    from sqlalchemy import select
    c,(a,b)=state
    token=login(c,"demo-admin")
    with Session(c.app.state.engine) as db:
        uid=db.scalar(select(User.id).where(User.login=="demo-resp"))
    with TestClient(c.app,base_url="https://testserver") as other:
        login(other,"demo-resp")
        response=c.post(f"/admin/users/{uid}/password",data={"csrf":token,"password":"synthetic-new-password"},follow_redirects=False)
        assert response.status_code==303
        assert other.get(f"/admin/organizations/{a}").status_code==401
        assert c.get("/admin").status_code==200
        csrf_token=csrf(other.get("/admin/login"))
        response=other.post("/admin/login",data={"login":"demo-resp","password":"synthetic-new-password","csrf":csrf_token},follow_redirects=False)
        assert response.status_code==303


def test_concurrent_login_and_password_reset(state,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from sqlalchemy import select
    import app.admin.routes as routes
    c,(a,b)=state
    token=login(c,"demo-admin")
    with Session(c.app.state.engine) as db:
        uid=db.scalar(select(User.id).where(User.login=="demo-resp"))
    entered=Event()
    release=Event()
    resetting=Event()
    original=routes.verify_password
    def verify(encoded,password):
        entered.set()
        if not release.wait(3):
            raise RuntimeError("Synthetic concurrency test timed out")
        return original(encoded,password)
    monkeypatch.setattr(routes,"verify_password",verify)
    with TestClient(c.app,base_url="https://testserver") as other:
        csrf_token=csrf(other.get("/admin/login"))
        def attempt():
            return other.post("/admin/login",data={"login":"demo-resp","password":"synthetic-test-password","csrf":csrf_token},follow_redirects=False)
        def reset():
            resetting.set()
            return c.post(f"/admin/users/{uid}/password",data={"csrf":token,"password":"synthetic-new-password"},follow_redirects=False)
        with ThreadPoolExecutor(max_workers=2) as pool:
            login_future=pool.submit(attempt)
            try:
                assert entered.wait(3)
                reset_future=pool.submit(reset)
                assert resetting.wait(3)
            finally:
                release.set()
            assert login_future.result(timeout=10).status_code==303
            assert reset_future.result(timeout=10).status_code==303
        assert other.get(f"/admin/organizations/{a}").status_code==401
        with Session(c.app.state.engine) as db:
            assert db.scalar(select(AuthSession).where(AuthSession.user_id==uid)) is None


def test_concurrent_admin_disable(state):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy import select,func
    c,_=state
    token=login(c,"demo-admin")
    with Session(c.app.state.engine) as db:
        first=db.scalar(select(User.id).where(User.login=="demo-admin"))
        db.add(User(login="demo-admin-two",password_hash=hash_password("synthetic-test-password"),role="admin",active=True))
        db.commit()
        second=db.scalar(select(User.id).where(User.login=="demo-admin-two"))
    with TestClient(c.app,base_url="https://testserver") as other:
        other_token=login(other,"demo-admin-two")
        barrier=Barrier(2,timeout=3)
        def disable(client,uid,csrf_token):
            barrier.wait()
            return client.post(f"/admin/users/{uid}/toggle",data={"csrf":csrf_token,"active":"false"},follow_redirects=False).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            one=pool.submit(disable,c,second,token)
            two=pool.submit(disable,other,first,other_token)
            assert sorted([one.result(timeout=10),two.result(timeout=10)])==[303,401]
    with Session(c.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.role=="admin",User.active.is_(True)))==1


def test_successful_logins_do_not_exhaust_limit(state):
    c,_=state
    for _ in range(6):
        token=login(c,"demo-admin")
        assert c.get("/admin").status_code==200
        assert c.post("/admin/logout",data={"csrf":token},follow_redirects=False).status_code==303


def test_successful_login_resets_counter(state):
    c,_=state
    def failures():
        token=csrf(c.get("/admin/login"))
        for _ in range(4):
            assert c.post("/admin/login",data={"login":"demo-admin","password":"wrong","csrf":token}).status_code==401
    failures()
    token=login(c,"demo-admin")
    c.post("/admin/logout",data={"csrf":token},follow_redirects=False)
    failures()


def test_ip_limit_counts_failures_across_logins(state):
    c,_=state
    token=csrf(c.get("/admin/login"))
    for i in range(30):
        assert c.post("/admin/login",data={"login":f"unknown-{i}","password":"wrong","csrf":token}).status_code==401
    assert c.post("/admin/login",data={"login":"demo-admin","password":"synthetic-test-password","csrf":token}).status_code==429


def test_redesigned_navigation_role_scope(state):
    c,(a,b)=state
    token=login(c,"demo-resp")
    response=c.get("/admin",follow_redirects=False)
    assert response.status_code==303
    assert response.headers["location"]==f"/admin/organizations/{a}/displays"
    html=c.get("/admin").text
    assert 'aria-label="Основное меню"' in html
    assert 'href="/admin/users"' not in html
    assert 'href="/admin/organizations"' not in html
    assert c.get("/admin/users").status_code==403
    assert c.get("/admin/organizations").status_code==403
    assert c.get("/admin/screens",follow_redirects=False).headers["location"]==f"/admin/organizations/{a}/displays"
    assert c.get(f"/admin/organizations/{b}/displays").status_code==403
    c.post("/admin/logout",data={"csrf":token},follow_redirects=False)
    login(c,"demo-admin")
    html=c.get("/admin").text
    assert "Обзор системы" in html and 'href="/admin/users"' in html
    assert c.get("/admin/organizations").status_code==200
    assert c.get("/admin/users").status_code==200
    assert c.get("/admin/screens").status_code==200
    assert c.get("/admin/templates").status_code==200


def test_screen_and_template_sections_scope(state):
    from app.models import Display
    c,(a,b)=state
    with Session(c.app.state.engine) as db:
        db.add_all([Display(organization_id=a,name="DEMO own board",slug="own-board",enabled=False,style={},filters={}),Display(organization_id=b,name="DEMO foreign board",slug="foreign-board",enabled=False,style={},filters={})])
        db.commit()
    token=login(c,"demo-resp")
    response=c.get("/admin/screens")
    assert "DEMO own board" in response.text and "DEMO foreign board" not in response.text
    assert c.get(f"/admin/organizations/{b}/templates").status_code==403
    assert c.get(f"/admin/organizations/{a}/templates").status_code==200
    c.post("/admin/logout",data={"csrf":token},follow_redirects=False)
    login(c,"demo-admin")
    response=c.get("/admin/screens")
    assert "DEMO own board" in response.text and "DEMO foreign board" in response.text
