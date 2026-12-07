"""Chromium runtime tests with synthetic API responses and actual JS/CSS."""
import json
import os
from pathlib import Path
import pytest

pytestmark=pytest.mark.skipif(os.getenv("RUN_BROWSER_TESTS")!="1",reason="Browser CI only")
ROOT=Path(__file__).resolve().parents[1]

def payload(version="v1",heading="DEMO Расписание"):
    return {"enabled":True,"version":version,"date":"2026-12-07","logo_url":None,
        "style":{"heading":heading,"background":"#ffffff","foreground":"#172033","accent":"#dbeafe",
            "rows":9,"seconds":3,"font_size":28,"show_clock":True,"show_updated":True,
            "highlight_today":True,"footer":"","empty_message":"Нет приёма","empty_detail":""},
        "data":{"status":"ready","updated":"2026-12-07T00:00:00+00:00",
            "days":[{"label":"07.12","today":True,"covered":True}],
            "rows":[{"building":"DEMO","room":str(i),"doctor":f"DEMO Врач {i:02d}",
                "specialty":"Терапевт","degree":"","cells":[["08:00–12:00","13:00–16:00"]]} for i in range(1,21)]}}

@pytest.fixture
def browser_page():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1920,"height":1080})
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        yield page,errors
        browser.close()

def test_pagination_polling_and_recovery(browser_page):
    from playwright.sync_api import expect
    page,errors=browser_page
    state={"payload":payload(),"offline":False,"heartbeat":0}
    initial=json.dumps(state["payload"],ensure_ascii=False)
    html='<meta charset="utf-8"><link rel="stylesheet" href="/static/tv.css"><div id="board" data-slug="demo"></div><script type="application/json" id="initial">'+initial+'</script><script src="/static/tv.js"></script>'
    def route(r):
        path=r.request.url.split("http://demo.test",1)[1]
        if path=="/display/demo": r.fulfill(body=html,content_type="text/html; charset=utf-8")
        elif path in ("/static/tv.js","/static/tv.css"):
            r.fulfill(body=(ROOT/"app"/path.lstrip("/")).read_text(),content_type="application/javascript" if path.endswith(".js") else "text/css")
        elif path.endswith("/snapshot"):
            if state["offline"]: r.abort()
            else: r.fulfill(json=state["payload"])
        elif path.endswith("/heartbeat"):
            state["heartbeat"]+=1
            r.fulfill(status=204)
        else: r.fulfill(status=404)
    page.route("http://demo.test/**",route)
    page.clock.install()
    page.goto("http://demo.test/display/demo")
    expect(page.locator("tbody tr")).to_have_count(9)
    expect(page.get_by_text("Страница 1 / 3")).to_be_visible()
    page.clock.run_for(3100)
    expect(page.get_by_text("Страница 2 / 3")).to_be_visible()
    page.clock.run_for(3100)
    expect(page.locator("tbody tr")).to_have_count(2)
    expect(page.get_by_text("DEMO Врач 20")).to_be_visible()
    page.clock.run_for(3100)
    expect(page.get_by_text("Страница 1 / 3")).to_be_visible()
    assert state["heartbeat"]>=1
    state["offline"]=True
    page.clock.run_for(16000)
    expect(page.locator("#offline")).to_be_visible()
    expect(page.locator("tbody tr").first).to_be_visible()
    state["offline"]=False
    state["payload"]=payload("v2","DEMO Новый заголовок")
    page.clock.run_for(16000)
    expect(page.get_by_role("heading",name="DEMO Новый заголовок")).to_be_visible()
    expect(page.locator("#offline")).to_have_count(0)
    state["payload"]={"enabled":False,"version":"disabled"}
    page.clock.run_for(16000)
    expect(page.get_by_text("Информационное табло временно недоступно")).to_be_visible()
    expect(page.locator("tbody tr")).to_have_count(0)
    assert not errors

def test_fullhd_4k(browser_page):
    from playwright.sync_api import expect
    page,errors=browser_page
    data=json.dumps(payload(),ensure_ascii=False)
    html='<meta charset="utf-8"><div id="board" data-slug="demo"></div><script type="application/json" id="initial">'+data+'</script>'
    def route(r):
        if r.request.url.endswith("/display/demo"):
            r.fulfill(body=html,content_type="text/html; charset=utf-8")
        elif r.request.url.endswith("/snapshot"):
            r.fulfill(json=payload())
        elif r.request.url.endswith("/heartbeat"):
            r.fulfill(status=204)
        else:
            r.fulfill(status=404)
    page.route("http://demo.test/**",route)
    page.goto("http://demo.test/display/demo")
    page.add_style_tag(path=str(ROOT/"app/static/tv.css"))
    page.add_script_tag(path=str(ROOT/"app/static/tv.js"))
    for width,height in [(1920,1080),(3840,2160)]:
        page.set_viewport_size({"width":width,"height":height})
        expect(page.locator("tbody tr")).to_have_count(9)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
    assert not errors


def test_cached_start_and_disable(browser_page):
    from playwright.sync_api import expect
    page,errors=browser_page
    state={"initial":payload(),"api":payload(),"down":False}
    key="archimed-schedule:v1:demo"
    def route(r):
        path=r.request.url.split("http://demo.test",1)[1]
        if path=="/display/demo":
            html='<meta charset="utf-8"><div id="board" data-slug="demo"></div><script type="application/json" id="initial">'+json.dumps(state["initial"],ensure_ascii=False)+'</script><script src="/static/tv.js"></script>'
            r.fulfill(body=html,content_type="text/html; charset=utf-8")
        elif path=="/static/tv.js":
            r.fulfill(body=(ROOT/"app/static/tv.js").read_text(),content_type="application/javascript")
        elif path.endswith("/snapshot"):
            if state["down"]: r.fulfill(status=503,json={"detail":"unavailable"})
            else: r.fulfill(json=state["api"])
        else: r.fulfill(status=204)
    page.route("http://demo.test/**",route)
    page.clock.install()
    page.goto("http://demo.test/display/demo")
    expect(page.locator("tbody tr")).to_have_count(9)
    assert page.evaluate("(key)=>localStorage.getItem(key)!==null",key)
    state["initial"]={"enabled":False,"unavailable":True,"version":"unavailable"}
    state["down"]=True
    page.reload()
    expect(page.locator("#offline")).to_be_visible()
    expect(page.locator("tbody tr")).to_have_count(9)
    state["down"]=False
    state["api"]={"enabled":False,"version":"disabled"}
    page.clock.run_for(16000)
    expect(page.get_by_text("Информационное табло временно недоступно")).to_be_visible()
    assert page.evaluate("(key)=>localStorage.getItem(key)===null",key)
    state["down"]=True
    page.reload()
    expect(page.get_by_text("Нет связи с сервером. Сохранённое расписание отсутствует.")).to_be_visible()
    expect(page.locator("tbody tr")).to_have_count(0)
    assert not errors

def test_invalid_cache(browser_page):
    from playwright.sync_api import expect
    page,errors=browser_page
    page.add_init_script("localStorage.setItem('archimed-schedule:v1:demo','broken-json')")
    def route(r):
        if r.request.url.endswith("/display/demo"):
            r.fulfill(body='<meta charset="utf-8"><div id="board" data-slug="demo"></div><script type="application/json" id="initial">{"enabled":false,"unavailable":true,"version":"unavailable"}</script><script src="/static/tv.js"></script>',content_type="text/html; charset=utf-8")
        elif r.request.url.endswith("/static/tv.js"):
            r.fulfill(body=(ROOT/"app/static/tv.js").read_text(),content_type="application/javascript")
        else: r.fulfill(status=503)
    page.route("http://demo.test/**",route)
    page.goto("http://demo.test/display/demo")
    expect(page.get_by_text("Нет связи с сервером. Сохранённое расписание отсутствует.")).to_be_visible()
    assert not errors


def test_preview_rotates_without_network_or_cache(browser_page):
    from playwright.sync_api import expect
    page,errors=browser_page
    calls=[]
    initial=payload()
    initial["style"]["footer"]="DEMO footer"
    html='<meta charset="utf-8"><link rel="stylesheet" href="/static/tv.css"><div id="board" data-slug="demo" data-preview="true"></div><script type="application/json" id="initial">'+json.dumps(initial,ensure_ascii=False)+'</script><script src="/static/tv.js"></script>'
    def route(r):
        path=r.request.url.split("http://demo.test",1)[1]
        if path=="/admin/displays/1/preview": r.fulfill(body=html,content_type="text/html; charset=utf-8")
        elif path in ("/static/tv.js","/static/tv.css"):
            r.fulfill(body=(ROOT/"app"/path.lstrip("/")).read_text(),content_type="application/javascript" if path.endswith(".js") else "text/css")
        else:
            calls.append(path)
            r.fulfill(status=404)
    page.route("http://demo.test/**",route)
    page.add_init_script("localStorage.setItem('archimed-schedule:v1:demo','existing')")
    page.clock.install()
    page.goto("http://demo.test/admin/displays/1/preview")
    expect(page.get_by_text("Страница 1 / 3")).to_be_visible()
    expect(page.get_by_text("DEMO footer")).to_be_visible()
    expect(page.get_by_text("Обновлено:",exact=False)).to_be_visible()
    page.clock.run_for(3100)
    expect(page.get_by_text("Страница 2 / 3")).to_be_visible()
    page.clock.run_for(16000)
    assert not [path for path in calls if path.startswith("/api/")]
    assert page.evaluate("localStorage.getItem('archimed-schedule:v1:demo')")=="existing"
    assert not errors
