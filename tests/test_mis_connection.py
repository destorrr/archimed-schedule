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
    assert "Encrypt={no}" in args[0] and "TrustServerCertificate={no}" in args[0]
    assert "ApplicationIntent={ReadOnly}" in args[0]
    assert kwargs=={"timeout":10,"autocommit":True,"readonly":True}
    assert conn.timeout==30
    assert "synthetic" not in repr(cfg)

@pytest.mark.parametrize("mode",["off","trust","strict"])
def test_preflight_synthetic_reads(mode):
    start,end=window(clinic_today())
    shifts=DemoSource().fetch(start,end)
    rows=[(s.source_id,s.doctor_id,s.room_id,(s.shift_date-EPOCH).days,s.start_minute,s.end_minute,s.day_type) for s in shifts]
    directory=Mock()
    directory.cursor.return_value.fetchall.side_effect=DemoDirectories().fetch()
    schedule=Mock()
    schedule.cursor.return_value.fetchall.return_value=rows
    connector=Mock(side_effect=[directory,schedule])
    config=MisConnection("synthetic.invalid","synthetic-user","synthetic-password",tls_mode=mode)
    result=check(lambda:config.connect(connector))
    assert connector.call_count==2
    assert result=={"buildings":2,"rooms":4,"doctors":14,"shifts":len(rows)}
    for conn in (directory,schedule):
        conn.close.assert_called_once()
        conn.cursor.return_value.close.assert_called_once()
        for call in conn.cursor.return_value.execute.call_args_list:
            assert call.args[0].strip().upper().startswith("SELECT ")


@pytest.mark.parametrize("mode,encrypt,trust",[("off","no","no"),("trust","yes","yes"),("strict","yes","no")])
def test_tls_modes_from_env(monkeypatch,mode,encrypt,trust):
    from app.config import Settings
    monkeypatch.setenv("POSTGRES_PASSWORD","synthetic")
    monkeypatch.setenv("MIS_PREFLIGHT_ENABLED","true")
    for key in ("SERVER","LOGIN","PASSWORD"):
        monkeypatch.setenv("MIS_"+key,"synthetic")
    monkeypatch.setenv("MIS_TLS_MODE",mode)
    assert Settings.from_env().mis_tls_mode==mode
    cfg=MisConnection.from_env()
    connector=Mock()
    cfg.connect(connector)
    value=connector.call_args.args[0]
    assert f"Encrypt={{{encrypt}}}" in value
    assert f"TrustServerCertificate={{{trust}}}" in value
    assert "ApplicationIntent={ReadOnly}" in value
    assert connector.call_args.kwargs["readonly"] is True

def test_missing_tls_mode_defaults_off(monkeypatch):
    from app.config import Settings
    monkeypatch.setenv("POSTGRES_PASSWORD","synthetic")
    monkeypatch.setenv("MIS_PREFLIGHT_ENABLED","true")
    for key in ("SERVER","LOGIN","PASSWORD"):
        monkeypatch.setenv("MIS_"+key,"synthetic")
    monkeypatch.delenv("MIS_TLS_MODE",raising=False)
    assert Settings.from_env().mis_tls_mode=="off"
    assert MisConnection.from_env().tls_mode=="off"

@pytest.mark.parametrize("value",["", "unknown", "STRICT", "synthetic-secret"])
def test_invalid_mode_rejected_without_echo(monkeypatch,value):
    from app.config import Settings
    monkeypatch.setenv("POSTGRES_PASSWORD","synthetic")
    monkeypatch.setenv("MIS_TLS_MODE",value)
    with pytest.raises(ValueError,match="MIS_TLS_MODE: допустимы только off, trust, strict") as err:
        Settings.from_env()
    assert str(err.value)=="MIS_TLS_MODE: допустимы только off, trust, strict"
    with pytest.raises(ValueError,match="MIS_TLS_MODE"):
        MisConnection.from_env()

@pytest.mark.parametrize("mode,count",[("off",1),("trust",1),("strict",0)])
def test_startup_warning(mode,count,caplog):
    from integration.archimed.connection import warn_tls_mode
    warn_tls_mode(mode)
    assert len(caplog.records)==count
    if count:
        assert "MIS_TLS_MODE="+mode in caplog.text

@pytest.mark.parametrize("mode,code",[("off","mis_tls_off_conflict"),("trust","mis_tls_failed"),("strict","mis_tls_failed")])
def test_force_encryption_failure_no_fallback(mode,code):
    from integration.archimed.connection import MisConnectionError
    cfg=MisConnection("synthetic.invalid","synthetic-login","synthetic-password",tls_mode=mode)
    connector=Mock(side_effect=RuntimeError("08001 SSL Provider: certificate verify failed: synthetic-password"))
    with pytest.raises(MisConnectionError) as err:
        cfg.connect(connector)
    assert err.value.code==code
    assert "synthetic" not in str(err.value)
    assert err.value.__suppress_context__
    if mode=="off":
        assert "Force Encryption=Yes" in str(err.value) and "trust" in str(err.value)
    connector.assert_called_once()

def test_other_connection_failure_does_not_guess_tls():
    from integration.archimed.connection import MisConnectionError
    cfg=MisConnection("synthetic.invalid","synthetic-login","synthetic-password")
    connector=Mock(side_effect=RuntimeError("08001 timeout synthetic-password"))
    with pytest.raises(MisConnectionError) as err:
        cfg.connect(connector)
    assert err.value.code=="mis_connect_failed"
    assert "synthetic" not in str(err.value)
    connector.assert_called_once()

def test_preflight_safe_force_encryption_diagnostic(monkeypatch,capsys):
    import sys
    from integration.archimed import preflight
    from integration.archimed.connection import MisConnectionError
    monkeypatch.setattr(sys,"argv",["preflight","--confirm-read-only"])
    monkeypatch.setattr(preflight.MisConnection,"from_env",lambda:MisConnection("synthetic.invalid","synthetic-login","synthetic-password"))
    monkeypatch.setattr(preflight,"check",Mock(side_effect=MisConnectionError("mis_tls_off_conflict")))
    assert preflight.main()==1
    output=capsys.readouterr().out
    assert "Force Encryption=Yes" in output and "trust" in output
    assert "synthetic" not in output
