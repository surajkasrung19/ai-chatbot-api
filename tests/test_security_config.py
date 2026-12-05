
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import validate_settings
from app.services.auth import (
    JWT_ALGORITHM,
    JWT_ISSUER,
    get_jwt_secret,
)


def test_valid_configuration(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("CHATBOT_PROVIDER", "rule-based")

    validate_settings()


def test_missing_jwt_secret(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)

    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        validate_settings()


def test_missing_groq_key(monkeypatch):
    monkeypatch.setenv("CHATBOT_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        validate_settings()


def test_unsupported_provider(monkeypatch):
    monkeypatch.setenv("CHATBOT_PROVIDER", "invalid-provider")

    with pytest.raises(RuntimeError, match="Unsupported"):
        validate_settings()


def test_expired_jwt_rejected(client):
    now = datetime.now(timezone.utc)

    expired_token = jwt.encode(
        {
            "sub": "example-user",
            "iss": JWT_ISSUER,
            "iat": now - timedelta(hours=1),
            "exp": now - timedelta(minutes=1),
        },
        get_jwt_secret(),
        algorithm=JWT_ALGORITHM,
    )

    response = client.post(
        "/chat",
        headers={
            "Authorization": f"Bearer {expired_token}"
        },
        json={"message": "Hello"},
    )

    assert response.status_code == 401