from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from ..config import DEV_JWT_SECRET, get_settings
from .errors import UnauthorizedError


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 210_000)
    return "pbkdf2_sha256$210000$%s$%s" % (
        base64.urlsafe_b64encode(salt).decode(),
        base64.urlsafe_b64encode(digest).decode(),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt_text, digest_text = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode())
        expected = base64.urlsafe_b64decode(digest_text.encode())
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(rounds))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _secret() -> bytes:
    settings = get_settings()
    if not settings.jwt_secret_key:
        if settings.environment == "production":
            raise RuntimeError(
                "JWT_SECRET_KEY (or TWIGGY_TOKEN_SECRET / SECRET_KEY) must be configured in production"
            )
        return DEV_JWT_SECRET.encode()
    return settings.jwt_secret_key.encode()


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def create_access_token(user_id: str, expires_seconds: int | None = None) -> str:
    settings = get_settings()
    expires_seconds = settings.jwt_expiry_seconds if expires_seconds is None else expires_seconds
    header = _b64(json.dumps({"alg": settings.jwt_algorithm, "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(
        json.dumps({"sub": user_id, "exp": int(time.time()) + expires_seconds}, separators=(",", ":")).encode()
    )
    signing_input = f"{header}.{payload}".encode()
    signature = _b64(hmac.new(_secret(), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"


def decode_access_token(token: str) -> str:
    try:
        header, payload, signature = token.split(".")
        settings = get_settings()
        header_claims = json.loads(_unb64(header))
        if header_claims.get("alg") != settings.jwt_algorithm:
            raise UnauthorizedError("Invalid authentication token")
        expected = _b64(hmac.new(_secret(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise UnauthorizedError("Invalid authentication token")
        claims = json.loads(_unb64(payload))
        if int(claims["exp"]) < int(time.time()):
            raise UnauthorizedError("Authentication token has expired")
        return str(claims["sub"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise UnauthorizedError("Invalid authentication token") from None
