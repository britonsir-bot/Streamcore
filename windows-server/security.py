from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any

PASSWORD_ITERATIONS = 600_000
ACCESS_TOKEN_SECONDS = 15 * 60
REFRESH_TOKEN_DAYS = 30


def configured_secret(security: dict[str, Any]) -> str:
    return os.environ.get("STREAMCORE_AUTH_SECRET") or str(security.get("token_secret", ""))


def bootstrap_secret(security: dict[str, Any]) -> str:
    return os.environ.get("STREAMCORE_BOOTSTRAP_TOKEN") or str(security.get("bootstrap_token", ""))


def hash_password(password: str) -> str:
    if len(password) < 12 or len(password) > 1024:
        raise ValueError("Password must contain between 12 and 1024 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return "pbkdf2_sha256$" + str(PASSWORD_ITERATIONS) + "$" + _b64encode(salt) + "$" + _b64encode(digest)


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_text, digest_text = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = _b64decode(salt_text)
        expected = _b64decode(digest_text)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, UnicodeError):
        return False


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def create_access_token(user_id: int, device_id: int, role: str, secret: str,
                        lifetime: int = ACCESS_TOKEN_SECONDS) -> tuple[str, int]:
    now = int(time.time())
    payload = {
        "sub": str(user_id), "did": int(device_id), "role": role,
        "iat": now, "exp": now + lifetime, "jti": secrets.token_urlsafe(12), "typ": "access",
    }
    header = {"alg": "HS256", "typ": "JWT"}
    body = _b64encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode())
    body += "." + _b64encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return body + "." + _b64encode(signature), payload["exp"]


def decode_access_token(token: str, secret: str) -> dict[str, Any]:
    try:
        header_text, payload_text, signature_text = token.split(".")
        signed = header_text + "." + payload_text
        expected = hmac.new(secret.encode("utf-8"), signed.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _b64decode(signature_text)):
            raise ValueError("Invalid access token signature.")
        header = json.loads(_b64decode(header_text))
        payload = json.loads(_b64decode(payload_text))
        if header != {"alg": "HS256", "typ": "JWT"}:
            raise ValueError("Unsupported access token.")
        if payload.get("typ") != "access" or int(payload.get("exp", 0)) <= int(time.time()):
            raise ValueError("Access token has expired.")
        if not payload.get("sub") or not payload.get("did") or payload.get("role") not in {"player", "admin"}:
            raise ValueError("Invalid access token claims.")
        return payload
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid or expired access token.") from exc


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_pairing_code() -> str:
    return secrets.token_urlsafe(24)


def hash_pairing_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def validate_server_binding(host: str, cfg: dict[str, Any]) -> None:
    security = cfg.get("security", {})
    auth_enabled = bool(security.get("authentication_enabled", False))
    if host not in {"127.0.0.1", "::1", "localhost"} and not auth_enabled:
        raise ValueError(
            "Refusing non-loopback server binding while authentication is disabled. "
            "Enable security.authentication_enabled and configure a strong token secret first."
        )
    if auth_enabled:
        if len(configured_secret(security).encode("utf-8")) < 32:
            raise ValueError(
                "Remote authentication requires STREAMCORE_AUTH_SECRET or security.token_secret "
                "with at least 32 UTF-8 bytes."
            )
        if len(bootstrap_secret(security).encode("utf-8")) < 32:
            raise ValueError(
                "Initial administrator setup requires STREAMCORE_BOOTSTRAP_TOKEN or "
                "security.bootstrap_token with at least 32 UTF-8 bytes."
            )
