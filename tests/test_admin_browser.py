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
