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
