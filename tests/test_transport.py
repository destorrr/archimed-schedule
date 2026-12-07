"""Transport checks without a real MIS or database."""
from types import SimpleNamespace
import pytest
from app.auth import secure_request
from app.config import Settings

@pytest.mark.parametrize("enabled,host,scheme,allowed", [
    (True,"127.0.0.1","http",True),
    (True,"192.0.2.1","http",True),
    (True,"203.0.113.10","http",False),
    (False,"127.0.0.1","http",False),
    (False,"203.0.113.10","https",True),
])
def test_transport(enabled,host,scheme,allowed):
    settings=Settings(db_password="synthetic",demo_http=enabled,demo_http_allowed_ips=("127.0.0.1","192.0.2.1"))
    request=SimpleNamespace(url=SimpleNamespace(scheme=scheme),client=SimpleNamespace(host=host),app=SimpleNamespace(state=SimpleNamespace(settings=settings)))
    assert secure_request(request)==allowed

@pytest.mark.parametrize("kwargs",[
    {"app_bind":"0.0.0.0"},
    {"demo_http_allowed_ips":("*",)},
    {"demo_http_allowed_ips":("192.0.2.0/24",)},
])
def test_invalid_demo_transport(kwargs):
    with pytest.raises(ValueError):
        Settings(db_password="synthetic",demo_http=True,**kwargs)


@pytest.mark.parametrize("value",["*","0.0.0.0/0","::/0","not-an-ip"])
def test_invalid_trusted_proxy(value):
    with pytest.raises(ValueError):
        Settings(db_password="synthetic",trusted_proxy_ips=(value,))


@pytest.mark.parametrize("peer,forwarded,expected",[
    ("192.0.2.10","https",303),
    ("192.0.2.10","http",403),
    ("203.0.113.10","https",403),
])
def test_proxy_transport(peer,forwarded,expected):
    from unittest.mock import patch
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.admin import routes
    # Stub only the database-dependent authentication route; retain actual
    # middleware and the transport guard.
    from fastapi import Request
    from app.auth import require_transport
    app=create_app(Settings(db_password="synthetic",trusted_proxy_ips=("192.0.2.10",)))
    @app.get("/transport-test")
    def probe(request:Request):
        require_transport(request)
        from fastapi.responses import RedirectResponse
        return RedirectResponse("/admin/login",status_code=303)
    with patch("app.main.enforce_mode"):
        with TestClient(app,client=(peer,50000)) as client:
            response=client.get("/transport-test",headers={"X-Forwarded-Proto":forwarded,"X-Forwarded-For":"203.0.113.20"},follow_redirects=False)
            assert response.status_code==expected
