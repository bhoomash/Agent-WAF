import time

import pytest
from jose import jwt

from app.auth import security
from app.config.settings import get_settings


def test_hash_and_verify_password_roundtrip():
    hashed = security.hash_password("CorrectHorseBatteryStaple")
    assert hashed != "CorrectHorseBatteryStaple"
    assert security.verify_password("CorrectHorseBatteryStaple", hashed) is True
    assert security.verify_password("WrongPassword", hashed) is False


def test_access_token_roundtrip():
    token = security.create_access_token(subject="user-123", role="admin")
    payload = security.decode_token(token)
    assert payload["sub"] == "user-123"
    assert payload["role"] == "admin"
    assert payload["type"] == "access"


def test_refresh_token_roundtrip():
    token = security.create_refresh_token(subject="user-123")
    payload = security.decode_token(token)
    assert payload["sub"] == "user-123"
    assert payload["type"] == "refresh"


def test_tampered_token_fails_to_decode():
    token = security.create_access_token(subject="user-123", role="admin")
    tampered = token[:-4] + ("A" if token[-4] != "A" else "B") + token[-3:]
    with pytest.raises(Exception):
        security.decode_token(tampered)


def test_expired_token_fails_to_decode(monkeypatch):
    settings = get_settings()
    # Build a token that already expired one second ago.
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    payload = {
        "sub": "user-123",
        "type": "access",
        "role": "admin",
        "iat": now - timedelta(minutes=5),
        "exp": now - timedelta(seconds=1),
    }
    expired_token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

    with pytest.raises(Exception):
        security.decode_token(expired_token)


def test_wrong_secret_fails_to_decode():
    token = security.create_access_token(subject="user-123", role="admin")
    with pytest.raises(Exception):
        jwt.decode(token, "wrong-secret-key", algorithms=[get_settings().JWT_ALGORITHM])


def test_generate_api_key_is_unique_and_reasonably_long():
    key1 = security.generate_api_key()
    key2 = security.generate_api_key()
    assert key1 != key2
    assert len(key1) >= 32


def test_hash_and_verify_api_key_roundtrip():
    key = security.generate_api_key()
    hashed = security.hash_api_key(key)
    assert hashed != key
    assert security.verify_api_key(key, hashed) is True
    assert security.verify_api_key("not-the-key", hashed) is False
