import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import jwt
from passlib.context import CryptContext

from app.config.settings import get_settings

settings = get_settings()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

__all__ = [
    "hash_password",
    "verify_password",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "generate_api_key",
    "hash_api_key",
    "verify_api_key",
    "hash_token",
    "verify_token_hash",
]


def _truncate_for_bcrypt(value: str) -> str:
    return value.encode("utf-8")[:72].decode("utf-8", errors="ignore")


def hash_password(password: str) -> str:
    return pwd_context.hash(_truncate_for_bcrypt(password))


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(_truncate_for_bcrypt(plain), hashed)


def _create_token(subject: str, token_type: str, expires_delta: timedelta, extra: dict[str, Any] | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(subject: str, role: str, extra: dict[str, Any] | None = None) -> str:
    payload = {"role": role}
    if extra:
        payload.update(extra)
    return _create_token(
        subject,
        "access",
        timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES),
        payload,
    )


def create_refresh_token(subject: str) -> str:
    return _create_token(
        subject,
        "refresh",
        timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
    )


def decode_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])


def generate_api_key() -> str:
    return secrets.token_urlsafe(32)


def hash_api_key(key: str) -> str:
    return pwd_context.hash(key)


def verify_api_key(key: str, hashed: str) -> bool:
    return pwd_context.verify(key, hashed)


def hash_token(token: str) -> str:
    """Hash an opaque, high-entropy token (e.g. a refresh JWT) for storage.

    bcrypt (used by hash_password/verify_password) silently truncates its
    input to 72 bytes, which is unsafe for long tokens: two distinct JWTs
    minted for the same subject frequently share an identical first-72-byte
    prefix (header + leading payload claims), so bcrypt would hash them to
    the same value and a verify() check would spuriously treat a rotated-out
    refresh token as still valid. Tokens already carry their own entropy, so
    a plain fixed-length hash (no per-value salt needed) is both correct and
    appropriately fast for a high-volume lookup like refresh-token rotation.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_token_hash(token: str, hashed: str) -> bool:
    return hmac.compare_digest(hash_token(token), hashed)
