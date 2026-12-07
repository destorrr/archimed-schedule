from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_settings_require_password():
    with pytest.raises(ValueError, match="POSTGRES_PASSWORD"):
        Settings()


def test_production_is_blocked():
    with pytest.raises(ValueError, match="PRODUCTION"):
        Settings(mode="PRODUCTION", db_password="synthetic")


def test_password_preserved_and_hidden():
    settings = Settings(db_password="test@:/%")
    assert settings.database_url.password == "test@:/%"
    assert "test@:/%" not in repr(settings)
    assert "test@:/%" not in str(settings.database_url)


@pytest.fixture
def client():
    with patch("app.main.enforce_mode"):
        with TestClient(create_app(Settings(db_password="synthetic"))) as client:
            yield client


def test_home(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Электронное расписание врачей" in response.text
    assert "DEMO" in response.text
    assert client.get("/static/base.css").status_code == 200
    assert client.get("/admin").status_code == 403


def test_liveness(client):
    assert client.get("/health/live").json() == {"status": "ok"}


@pytest.mark.parametrize("available,code", [(True, 200), (False, 503)])
def test_readiness(client, available, code):
    with patch("app.main.database_ready", return_value=available):
        response = client.get("/health/ready")
    assert response.status_code == code
    assert response.json() == {"status": "ok" if available else "unavailable"}


def test_startup_fails_closed():
    with patch("app.main.enforce_mode",side_effect=RuntimeError("mode mismatch")):
        with pytest.raises(RuntimeError,match="mode mismatch"):
            with TestClient(create_app(Settings(db_password="synthetic"))):
                pytest.fail("Application must not start")
