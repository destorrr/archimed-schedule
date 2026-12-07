from unittest.mock import Mock
import pytest
from integration.archimed.connection import MisConnection
from integration.archimed.preflight import check
from integration.archimed.directories import DemoDirectories
from integration.archimed.source import DemoSource,EPOCH,clinic_today,window

def test_explicit_gate(monkeypatch):
    monkeypatch.delenv("MIS_PREFLIGHT_ENABLED",raising=False)
    with pytest.raises(ValueError): MisConnection.from_env()

def test_odbc_options_and_escaping():
    cfg=MisConnection("synthetic.invalid","synthetic-user","synthetic};UID=other")
    connect=Mock()
    conn=cfg.connect(connect)
    args,kwargs=connect.call_args
    assert "PWD={synthetic}};UID=other}" in args[0]
    assert "Encrypt={yes}" in args[0] and "TrustServerCertificate={no}" in args[0]
    assert "ApplicationIntent={ReadOnly}" in args[0]
    assert kwargs=={"timeout":10,"autocommit":True,"readonly":True}
    assert conn.timeout==30
    assert "synthetic" not in repr(cfg)

def test_preflight_synthetic_reads():
    start,end=window(clinic_today())
    shifts=DemoSource().fetch(start,end)
    rows=[(s.source_id,s.doctor_id,s.room_id,(s.shift_date-EPOCH).days,s.start_minute,s.end_minute,s.day_type) for s in shifts]
    directory=Mock()
    directory.cursor.return_value.fetchall.side_effect=DemoDirectories().fetch()
    schedule=Mock()
    schedule.cursor.return_value.fetchall.return_value=rows
    connector=Mock(side_effect=[directory,schedule])
    result=check(connector)
    assert result=={"buildings":2,"rooms":4,"doctors":14,"shifts":len(rows)}
    for conn in (directory,schedule):
        conn.close.assert_called_once()
        conn.cursor.return_value.close.assert_called_once()
        for call in conn.cursor.return_value.execute.call_args_list:
            assert call.args[0].strip().upper().startswith("SELECT ")
