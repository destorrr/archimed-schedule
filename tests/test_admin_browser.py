"""Browser checks using actual templates and locally built frontend assets."""
import os
from pathlib import Path
from types import SimpleNamespace
import pytest

pytestmark=pytest.mark.skipif(os.getenv("RUN_BROWSER_TESTS")!="1",reason="Browser CI only")
ROOT=Path(__file__).resolve().parents[1]

def test_sync_status_partial_refresh():
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from playwright.sync_api import sync_playwright, expect
    env=Environment(loader=FileSystemLoader(ROOT/"app/templates"),autoescape=select_autoescape())
    template=env.get_template("sync.html")
    vendor=Path(os.environ["ADMIN_VENDOR_DIR"])
    requests=[]
    def render(count):
        return template.render(mode="DEMO",user=SimpleNamespace(role="admin"),
            state=SimpleNamespace(last_success="2026-12-07",start_date="2026-12-07",end_date="2026-12-13",row_count=count),
            csrf="synthetic",retention={},retention_labels={},runs=[])
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        def route(r):
            path=r.request.url.split("http://demo.test",1)[1]
            if path=="/admin/sync":
                partial=r.request.headers.get("hx-request")=="true"
                requests.append(partial)
                r.fulfill(body=render(42 if partial else 10),content_type="text/html; charset=utf-8")
            elif path.startswith("/static/vendor/"):
                name=path.rsplit("/",1)[1]
                r.fulfill(body=(vendor/name).read_bytes(),content_type="text/css" if name.endswith(".css") else "application/javascript")
            elif path=="/static/base.css":
                r.fulfill(body=(ROOT/"app/static/base.css").read_bytes(),content_type="text/css")
            else: r.fulfill(status=404)
        page.route("http://demo.test/**",route)
        page.goto("http://demo.test/admin/sync")
        expect(page.locator("#sync-status")).to_contain_text("Смен: 10")
        page.locator('input[name="seconds"]').fill("123")
        page.get_by_role("link",name="Обновить статус").click()
        expect(page.locator("#sync-status")).to_contain_text("Смен: 42")
        expect(page.locator('input[name="seconds"]')).to_have_value("123")
        assert requests==[False,True]
        assert not errors
        browser.close()


def test_admin_shell_navigation():
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from playwright.sync_api import sync_playwright, expect
    env=Environment(loader=FileSystemLoader(ROOT/"app/templates"),autoescape=select_autoescape())
    template=env.get_template("admin.html")
    vendor=Path(os.environ["ADMIN_VENDOR_DIR"])
    html=template.render(user=SimpleNamespace(role="admin",login="demo-admin"),csrf="synthetic",mode="DEMO",
        orgs=[SimpleNamespace(id=1,name="DEMO A",active=True)],counts={1:3},display_count=3,doctor_count=14,state=None)
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1440,"height":900})
        def route(r):
            path=r.request.url.split("http://demo.test",1)[1]
            if path=="/admin": r.fulfill(body=html,content_type="text/html; charset=utf-8")
            elif path=="/static/base.css": r.fulfill(body=(ROOT/"app/static/base.css").read_bytes(),content_type="text/css")
            elif path.startswith("/static/vendor/"):
                name=path.rsplit("/",1)[1]
                r.fulfill(body=(vendor/name).read_bytes(),content_type="text/css" if name.endswith(".css") else "font/woff2")
            else: r.fulfill(status=404)
        page.route("http://demo.test/**",route)
        page.goto("http://demo.test/admin")
        expect(page.get_by_role("heading",name="Обзор системы")).to_be_visible()
        expect(page.locator("nav a[aria-current=page]")).to_contain_text("Главная")
        assert page.locator(".admin-sidebar").bounding_box()["width"]==232
        assert page.locator(".admin-workspace").bounding_box()["x"]>=232
        assert page.locator(".metric").count()==4
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()


def test_management_tables_and_dialogs():
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from playwright.sync_api import sync_playwright, expect
    env=Environment(loader=FileSystemLoader(ROOT/"app/templates"),autoescape=select_autoescape())
    vendor=Path(os.environ["ADMIN_VENDOR_DIR"])
    orgs=[SimpleNamespace(id=1,name="DEMO A",active=True),SimpleNamespace(id=2,name="DEMO B",active=False)]
    users=[SimpleNamespace(id=1,login="demo-admin",role="admin",active=True,organization_id=None),
           SimpleNamespace(id=2,login="demo-resp",role="responsible",active=True,organization_id=1)]
    context=dict(user=users[0],csrf="synthetic",orgs=orgs,users=users)
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1440,"height":900})
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        def route(r):
            path=r.request.url.split("http://demo.test",1)[1]
            if path in ("/admin/organizations","/admin/users"):
                name=path.rsplit("/",1)[1]+".html"
                r.fulfill(body=env.get_template(name).render(**context),content_type="text/html; charset=utf-8")
            elif path in ("/static/base.css","/static/admin_tables.js"):
                r.fulfill(body=(ROOT/"app"/path.lstrip("/")).read_bytes(),content_type="text/css" if path.endswith(".css") else "application/javascript")
            elif path.startswith("/static/vendor/"):
                name=path.rsplit("/",1)[1]
                r.fulfill(body=(vendor/name).read_bytes(),content_type="text/css" if name.endswith(".css") else "font/woff2")
            else: r.fulfill(status=404)
        page.route("http://demo.test/**",route)
        page.goto("http://demo.test/admin/organizations")
        expect(page.locator("dialog[open]")).to_have_count(0)
        page.get_by_role("searchbox").fill("DEMO B")
        expect(page.locator("tr[data-search-row]:visible")).to_have_count(1)
        page.get_by_role("searchbox").fill("")
        page.locator('[data-dialog="org-rename-1"]').click()
        dialog=page.locator("#org-rename-1")
        expect(dialog).to_be_visible()
        expect(dialog.locator('input[name="name"]')).to_have_value("DEMO A")
        dialog.locator('input[name="name"]').fill("Cancelled")
        dialog.get_by_role("button",name="Отмена").click()
        page.locator('[data-dialog="org-rename-1"]').click()
        expect(dialog.locator('input[name="name"]')).to_have_value("DEMO A")
        page.keyboard.press("Escape")
        expect(dialog).not_to_be_visible()
        page.goto("http://demo.test/admin/users")
        page.locator('[data-dialog="user-create"]').click()
        dialog=page.locator("#user-create")
        dialog.locator('select[name="role"]').select_option("admin")
        expect(dialog.locator('select[name="organization_id"]')).to_be_disabled()
        dialog.locator('select[name="role"]').select_option("responsible")
        expect(dialog.locator('select[name="organization_id"]')).to_be_enabled()
        expect(dialog.locator('select[name="organization_id"] option')).to_have_count(2)
        dialog.get_by_role("button",name="Отмена").click()
        page.locator('[data-dialog="user-password-2"]').click()
        expect(page.locator("#user-password-2")).to_be_visible()
        assert not errors
        browser.close()


def test_screen_list_switch_and_filter():
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from playwright.sync_api import sync_playwright, expect
    env=Environment(loader=FileSystemLoader(ROOT/"app/templates"),autoescape=select_autoescape())
    orgs=[SimpleNamespace(id=1,name="DEMO A",active=True),SimpleNamespace(id=2,name="DEMO B",active=True)]
    displays=[SimpleNamespace(id=1,name="DEMO East",slug="east",organization_id=1,enabled=True),SimpleNamespace(id=2,name="DEMO West",slug="west",organization_id=2,enabled=False)]
    style=dict(background="#ffffff",foreground="#172033",header_color="#164b63",stripe_color="#edf3f7",heading="DEMO Расписание")
    html=env.get_template("displays.html").render(user=SimpleNamespace(role="admin",login="demo-admin"),csrf="synthetic",org=None,orgs=orgs,org_names={1:"DEMO A",2:"DEMO B"},displays=displays,styles={1:style,2:style},active_ids={1})
    vendor=Path(os.environ["ADMIN_VENDOR_DIR"])
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1440,"height":900})
        calls=[]
        def route(r):
            path=r.request.url.split("http://demo.test",1)[1]
            calls.append(path)
            if path=="/admin/screens": r.fulfill(body=html,content_type="text/html; charset=utf-8")
            elif path in ("/static/base.css","/static/admin_tables.js","/static/screens_list.js"):
                r.fulfill(body=(ROOT/"app"/path.lstrip("/")).read_bytes(),content_type="text/css" if path.endswith(".css") else "application/javascript")
            elif path.startswith("/static/vendor/"):
                name=path.rsplit("/",1)[1]
                r.fulfill(body=(vendor/name).read_bytes(),content_type="text/css" if name.endswith(".css") else "font/woff2")
            else: r.fulfill(status=404)
        page.route("http://demo.test/**",route)
        page.goto("http://demo.test/admin/screens")
        expect(page.locator("#screen-table tr[data-screen-row]:visible")).to_have_count(2)
        page.locator("#screen-org").select_option("2")
        expect(page.locator("#screen-table tr[data-screen-row]:visible")).to_have_count(1)
        page.get_by_role("button",name="Карточки").click()
        expect(page.locator(".screen-card:visible")).to_have_count(1)
        expect(page.locator(".screen-card:visible")).to_contain_text("DEMO West")
        page.locator("#screen-search").fill("east")
        expect(page.locator(".screen-card:visible")).to_have_count(0)
        page.locator("#screen-org").select_option("")
        expect(page.locator(".screen-card:visible")).to_have_count(1)
        page.locator(".screen-card:visible [data-dialog='copy-1']").click()
        expect(page.locator("#copy-1")).to_be_visible()
        assert not [path for path in calls if path.startswith("/api/")]
        browser.close()


def test_directory_tabs_and_edit_dialog():
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from playwright.sync_api import sync_playwright, expect
    env=Environment(loader=FileSystemLoader(ROOT/"app/templates"),autoescape=select_autoescape())
    vendor=Path(os.environ["ADMIN_VENDOR_DIR"])
    org=SimpleNamespace(id=1,name="DEMO A")
    building=SimpleNamespace(source_id=1,name="DEMO Корпус А",active=True)
    room=SimpleNamespace(source_id=1,number="101",name="DEMO Кабинет",building_id=1,active=True)
    doctor=SimpleNamespace(source_id=1,fullname="DEMO Врач",is_reception=True,active=True)
    ctx=dict(user=SimpleNamespace(role="responsible",login="demo-resp"),csrf="synthetic",mode="DEMO",state=None,orgs=[org],buildings=[(building,SimpleNamespace(organization_id=1),None)],rooms=[(room,None)],doctors=[(doctor,SimpleNamespace(name="Терапевт"),None)],overrides={(1,1):None})
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1440,"height":900})
        def route(r):
            path=r.request.url.split("http://demo.test",1)[1]
            if path.startswith("/admin/directories"):
                tab=path.split("tab=")[-1] if "tab=" in path else "buildings"
                r.fulfill(body=env.get_template("directories.html").render(tab=tab,**ctx),content_type="text/html; charset=utf-8")
            elif path in ("/static/base.css","/static/admin_tables.js"):
                r.fulfill(body=(ROOT/"app"/path.lstrip("/")).read_bytes(),content_type="text/css" if path.endswith(".css") else "application/javascript")
            elif path.startswith("/static/vendor/"):
                name=path.rsplit("/",1)[1]
                r.fulfill(body=(vendor/name).read_bytes(),content_type="text/css" if name.endswith(".css") else "font/woff2")
            else: r.fulfill(status=404)
        page.route("http://demo.test/**",route)
        page.goto("http://demo.test/admin/directories")
        expect(page.locator("tr[data-search-row]")).to_have_count(1)
        expect(page.locator("[data-dialog]")).to_have_count(0)
        page.get_by_role("link",name="Кабинеты 1").click()
        page.get_by_role("searchbox").fill("101")
        expect(page.locator("tr[data-search-row]:visible")).to_have_count(1)
        page.locator('[data-dialog="room-1"]').click()
        expect(page.locator("#room-1")).to_be_visible()
        page.keyboard.press("Escape")
        page.get_by_role("link",name="Врачи 1").click()
        page.locator('[data-dialog="doctor-1"]').click()
        expect(page.locator("#doctor-1")).to_be_visible()
        expect(page.locator("#doctor-1 form")).to_have_count(1)
        expect(page.locator('#doctor-1 input[name="organization_id"]')).to_have_value("1")
        browser.close()
