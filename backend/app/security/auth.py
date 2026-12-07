import base64
import binascii
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings

bearer = HTTPBearer(auto_error=False)
SESSION_SECONDS = 8 * 60 * 60


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 240_000)
    return f"pbkdf2_sha256$240000${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        method, rounds, salt_hex, digest_hex = stored.split("$")
        if method != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(rounds))
        return hmac.compare_digest(digest, bytes.fromhex(digest_hex))
    except (ValueError, TypeError):
        return False


def get_account(username: str) -> tuple[str, str] | None:
    settings = get_settings()
    if username == settings.sigma_username and settings.sigma_password_hash:
        return settings.sigma_password_hash, "Alexander Sabogal"
    if settings.database_url:
        from app.repositories.accounts import find_account

        return find_account(username)
    if not settings.sigma_users_file:
        return None
    try:
        users = json.loads(Path(settings.sigma_users_file).read_text(encoding="utf-8"))
        user = users.get(username)
        if isinstance(user, dict) and isinstance(user.get("password_hash"), str) and isinstance(user.get("name"), str):
            return user["password_hash"], user["name"]
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return None


def make_token(username: str, secret: str) -> str:
    payload = {"sub": username, "exp": int(time.time()) + SESSION_SECONDS}
    data = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).rstrip(b"=")
    signature = hmac.new(secret.encode(), data, hashlib.sha256).digest()
    return f"{data.decode()}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"


async def require_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),  # noqa: B008
) -> str:
    settings = get_settings()
    if not credentials or not settings.sigma_session_secret:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Inicia sesión para continuar")
    try:
        data, signature = credentials.credentials.split(".", 1)
        expected = hmac.new(settings.sigma_session_secret.encode(), data.encode(), hashlib.sha256).digest()
        supplied = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
        payload = json.loads(base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)))
        if not hmac.compare_digest(expected, supplied):
            raise ValueError("Firma inválida")
        if not isinstance(payload, dict) or not get_account(payload.get("sub", "")) or payload.get("exp", 0) < time.time():
            raise ValueError("Sesión vencida")
        return str(payload["sub"])
    except (ValueError, KeyError, TypeError, AttributeError, binascii.Error, json.JSONDecodeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesión inválida o vencida") from None
