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
    page.evaluate("async()=>{await document.fonts.ready; await new Promise(requestAnimationFrame);}")
    for width,height in [(1920,1080),(3840,2160)]:
        page.set_viewport_size({"width":width,"height":height})
        page.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
        expect(page.locator("tbody tr")).to_have_count(9)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
        bounds=page.evaluate('()=>({table:document.querySelector("table").getBoundingClientRect().bottom,footer:document.querySelector("footer").getBoundingClientRect().top,bottom:document.querySelector("footer").getBoundingClientRect().bottom})')
        assert bounds["table"]<=bounds["footer"]
        assert bounds["bottom"]<=height
        assert page.locator("tbody tr").first.locator(".interval").all_text_contents()==["08:00–12:00","13:00–16:00"]
    assert not errors


def test_cached_start_and_disable(browser_page):
    from playwright.sync_api import expect
    page,errors=browser_page
    state={"initial":payload(),"api":payload(),"down":False}
    key="archimed-schedule:v1:demo"
    def route(r):
        path=r.request.url.split("http://demo.test",1)[1]
        if path=="/display/demo":
            html='<meta charset="utf-8"><link rel="stylesheet" href="/static/tv.css"><div id="board" data-slug="demo"></div><script type="application/json" id="initial">'+json.dumps(state["initial"],ensure_ascii=False)+'</script><script src="/static/tv.js"></script>'
            r.fulfill(body=html,content_type="text/html; charset=utf-8")
        elif path in ("/static/tv.js","/static/tv.css"):
            r.fulfill(body=(ROOT/"app"/path.lstrip("/")).read_text(),content_type="application/javascript" if path.endswith(".js") else "text/css")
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
            r.fulfill(body='<meta charset="utf-8"><link rel="stylesheet" href="/static/tv.css"><div id="board" data-slug="demo"></div><script type="application/json" id="initial">{"enabled":false,"unavailable":true,"version":"unavailable"}</script><script src="/static/tv.js"></script>',content_type="text/html; charset=utf-8")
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

def test_weekly_variable_height_pages(browser_page):
    page,errors=browser_page
    data=payload()
    data["style"].update(rows=9,seconds=3,font_size=28)
    data["data"]["days"]=[{"label":f"{7+i:02d}.12","weekday":["Пн","Вт","Ср","Чт","Пт","Сб","Вс"][i],"today":i==0,"covered":True} for i in range(7)]
    for i,row in enumerate(data["data"]["rows"]):
        row["doctor"]=f"DEMO Врач {i+1:02d} Длинное Имя Отчество"
        row["cells"]=[["08:00–09:00","12:00–13:00","16:00–17:00"] if i%2==0 else ["09:00–14:00"] for _ in range(7)]
    html='<meta charset="utf-8"><div id="board" data-preview="true" data-slug="demo"></div><script type="application/json" id="initial">'+json.dumps(data,ensure_ascii=False)+'</script>'
    page.set_content(html)
    page.add_style_tag(path=str(ROOT/"app/static/tv.css"))
    page.clock.install()
    page.add_script_tag(path=str(ROOT/"app/static/tv.js"))
    page.evaluate("()=>document.fonts.ready")
    page.clock.run_for(50)
    for width,height in [(1920,1080),(3840,2160)]:
        page.set_viewport_size({"width":width,"height":height})
        page.clock.run_for(50)
        assert page.locator("thead .weekday").all_text_contents()==["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]
        seen=[]
        pages=int(page.locator(".page-number").inner_text().split("/")[-1])
        for _ in range(pages):
            frame=page.evaluate('''()=>({
                names:Array.from(document.querySelectorAll("tbody tr td:nth-child(2) strong"),e=>e.textContent),
                table:document.querySelector("table").getBoundingClientRect().bottom,
                footer:document.querySelector("footer").getBoundingClientRect().top,
                bottom:document.querySelector("footer").getBoundingClientRect().bottom
            })''')
            seen.extend(frame["names"])
            assert frame["table"]<=frame["footer"]
            assert frame["bottom"]<=height
            assert 0<len(frame["names"])<=9
            page.clock.run_for(3000)
        assert sorted(seen)==sorted(row["doctor"] for row in data["data"]["rows"])
    assert not errors


def test_theme_alignment(browser_page):
    page,errors=browser_page
    data=payload()
    data["style"].update(header_color="#1e3c50",background="#142330",foreground="#ffffff",stripe_color="#203442",accent="#28495b",accent_heading="#91d1eb")
    data["data"]["days"]=[{"label":"07.12","weekday":"Пн","today":True,"covered":True},{"label":"08.12","weekday":"Вт","today":False,"covered":True}]
    for row in data["data"]["rows"]:
        row["cells"].append(["09:00–14:00"])
    html='<meta charset="utf-8"><div id="board" data-preview="true" data-slug="demo"></div><script type="application/json" id="initial">'+json.dumps(data,ensure_ascii=False)+'</script>'
    page.set_content(html)
    page.add_style_tag(path=str(ROOT/"app/static/tv.css"))
    page.add_script_tag(path=str(ROOT/"app/static/tv.js"))
    assert page.locator("header").evaluate("(e)=>getComputedStyle(e).backgroundColor")=="rgb(30, 60, 80)"
    for index in (3,4):
        heading=page.locator(f"thead th:nth-child({index})").bounding_box()
        cell=page.locator(f"tbody tr:first-child td:nth-child({index}) .interval").first.bounding_box()
        assert abs(heading["x"]+heading["width"]/2-cell["x"]-cell["width"]/2)<1
        assert page.locator(f"thead th:nth-child({index})").evaluate("(e)=>getComputedStyle(e).textAlign")=="center"
        assert page.locator(f"tbody tr:first-child td:nth-child({index}) .interval").first.evaluate("(e)=>getComputedStyle(e).textAlign")=="center"
    assert not errors


def test_local_inter_font(browser_page):
    page,errors=browser_page
    vendor=Path(os.environ["ADMIN_VENDOR_DIR"])
    data=payload()
    html='<meta charset="utf-8"><link rel="stylesheet" href="/static/tv.css"><div id="board" data-preview="true" data-slug="demo"></div><script type="application/json" id="initial">'+json.dumps(data,ensure_ascii=False)+'</script><script src="/static/tv.js"></script>'
    def route(r):
        path=r.request.url.split("http://demo.test",1)[1]
        if path=="/display/demo":
            r.fulfill(body=html,content_type="text/html; charset=utf-8")
        elif path.startswith("/static/vendor/inter-"):
            r.fulfill(body=(vendor/path.rsplit("/",1)[1]).read_bytes(),content_type="font/woff2" if path.endswith("woff2") else "font/woff")
        elif path in ("/static/tv.js","/static/tv.css"):
            r.fulfill(body=(ROOT/"app"/path.lstrip("/")).read_text(),content_type="application/javascript" if path.endswith(".js") else "text/css")
        else:
            r.fulfill(status=404)
    page.route("http://demo.test/**",route)
    page.goto("http://demo.test/display/demo")
    assert page.evaluate("async()=>{await document.fonts.load('400 28px Inter','Врач');return Array.from(document.fonts).some(f=>f.family==='Inter'&&f.status==='loaded'&&f.unicodeRange.includes('400'));}")
    page.evaluate("()=>document.fonts.ready")
    table=page.locator("table").bounding_box()
    footer=page.locator("footer").bounding_box()
    assert table["y"]+table["height"]<=footer["y"]
    assert footer["y"]+footer["height"]<=1080
    assert not errors
