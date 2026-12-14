from datetime import timedelta

import bcrypt
import jwt

from app.core.config import settings
from app.core.db import utcnow


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_access_token(auth_user_id: str, extra: dict | None = None) -> str:
    now = utcnow()
    payload = {
        "sub": auth_user_id,
        "role": "authenticated",
        "aud": "authenticated",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)).timestamp()),
        "iss": "danceflow-local",
        **(extra or {}),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> dict:
    """Validate a JWT. Local tokens use JWT_SECRET; Supabase tokens use SUPABASE_JWT_SECRET."""
    if settings.AUTH_PROVIDER == "supabase":
        if not settings.SUPABASE_JWT_SECRET:
            raise jwt.InvalidTokenError("SUPABASE_JWT_SECRET not configured")
        return jwt.decode(token, settings.SUPABASE_JWT_SECRET, algorithms=["HS256"], audience="authenticated")
    return jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"], audience="authenticated")


def sign_payload(payload: dict, minutes: int) -> str:
    """Short-lived signed token for local upload/download URLs."""
    body = {**payload, "exp": int((utcnow() + timedelta(minutes=minutes)).timestamp()), "aud": "media"}
    return jwt.encode(body, settings.JWT_SECRET, algorithm="HS256")


def verify_signed_payload(token: str) -> dict:
    return jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"], audience="media")
