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
    a,b=sources(cfg)
    assert isinstance(a,ArchimedSource) and isinstance(b,ArchimedDirectories)
    with pytest.raises(ValueError): sources(cfg,True)
