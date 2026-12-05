import pytest
from fastapi.testclient import TestClient

from app.main import app

def test_app_lifespan_calls_configuration_validator(monkeypatch):
    """Catches the accidental `validate_settings` (without `()`) bug."""

    def invalid_settings():
        raise RuntimeError("startup validator was called")

    monkeypatch.setattr("app.main.validate_settings", invalid_settings)

    with pytest.raises(RuntimeError, match="startup validator was called"):
        with TestClient(app):
            pass