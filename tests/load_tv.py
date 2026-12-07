"""Synthetic load test for a disposable DEMO Compose stack. No external targets."""
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen

def seed():
    from app.config import Settings
    from app.db import build_engine
    from app.models import Display,Organization,OrganizationBuilding
    from sqlalchemy.orm import Session
    from integration.archimed.directories import DemoDirectories,sync_directories
    from integration.archimed.sync import run_once
    from integration.archimed.source import DemoSource
    engine=build_engine(Settings.from_env())
    try:
        assert sync_directories(engine,DemoDirectories())=="success"
        assert run_once(engine,DemoSource())=="success"
        with Session(engine) as db:
            org=Organization(name="DEMO load",active=True)
            db.add(org);db.flush()
            assignment=db.get(OrganizationBuilding,1)
            if assignment: assignment.organization_id=org.id
            else: db.add(OrganizationBuilding(building_id=1,organization_id=org.id))
            for i in range(20):
                db.add(Display(organization_id=org.id,name=f"DEMO load {i}",slug=f"demo-load-{i}",enabled=True,style={},filters={"buildings":[1]}))
            db.commit()
    finally: engine.dispose()

def screen(i):
    url=f"http://127.0.0.1:8000/api/displays/demo-load-{i}"
    started=time.monotonic()
    with urlopen(url+"/snapshot",timeout=10) as r:
        data=json.load(r)
        assert data["enabled"] and data["version"] and data["data"]["rows"]
        assert set(data)=={"enabled","version","style","data","logo_url","date"}
        assert all(set(row)=={"doctor","room","building","specialty","degree","cells"} for row in data["data"]["rows"])
    with urlopen(Request(url+"/heartbeat",method="POST"),timeout=10) as r:
        assert r.status==204
    return time.monotonic()-started

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["seed"]: seed()
    elif sys.argv[1:]==["run"]:
        samples=[]
        with ThreadPoolExecutor(max_workers=20) as pool:
            for cycle in range(4):
                samples.extend(pool.map(screen,range(20)))
                if cycle<3: time.sleep(15)
        ordered=sorted(samples)
        p95=ordered[int(len(ordered)*.95)-1]
        print(f"DEMO: {len(samples)} snapshot+heartbeat pairs; p95={p95:.3f}s; max={max(samples):.3f}s")
        assert p95<5 and max(samples)<10
    else: raise SystemExit("Specify seed or run")
