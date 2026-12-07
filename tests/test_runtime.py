import pytest
from app.config import Settings
from integration.archimed.runtime import sources
from integration.archimed.source import DemoSource,ArchimedSource
from integration.archimed.directories import DemoDirectories,ArchimedDirectories

def test_demo_default(monkeypatch):
    monkeypatch.setenv("MIS_PREFLIGHT_ENABLED","true")
    a,b=sources(Settings(db_password="synthetic"))
    assert isinstance(a,DemoSource) and isinstance(b,DemoDirectories)

def test_production_requires_all_gates(monkeypatch):
    with pytest.raises(ValueError): Settings(mode="PRODUCTION",db_password="synthetic")
    with pytest.raises(ValueError): Settings(db_name="schedule_production",db_password="synthetic")
    cfg=Settings(mode="PRODUCTION",production_approved=True,db_name="schedule_production",db_password="synthetic")
    monkeypatch.setenv("MIS_PREFLIGHT_ENABLED","false")
    with pytest.raises(ValueError): sources(cfg)
    monkeypatch.setenv("MIS_PREFLIGHT_ENABLED","true")
    for key in ("SERVER","LOGIN","PASSWORD"): monkeypatch.setenv("MIS_"+key,"synthetic")
    monkeypatch.setattr("integration.archimed.runtime.verify_driver",lambda:None)
    a,b=sources(cfg)
    assert isinstance(a,ArchimedSource) and isinstance(b,ArchimedDirectories)
    with pytest.raises(ValueError): sources(cfg,True)


def test_missing_driver(monkeypatch):
    import sys
    from types import SimpleNamespace
    from integration.archimed.runtime import verify_driver
    monkeypatch.setitem(sys.modules,"pyodbc",SimpleNamespace(drivers=lambda:[]))
    with pytest.raises(ValueError,match="ODBC Driver 18"): verify_driver()
