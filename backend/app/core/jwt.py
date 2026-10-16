"""
JWT utilities for access tokens.

Access tokens are short-lived JWTs containing:
  - sub: user UUID as string
  - iat: issued-at (unix seconds)
  - exp: expiry (unix seconds)
  - type: "access"

Refresh tokens are NOT JWTs. They are opaque random strings stored
hashed in the database. See app/services/auth_service.py.
"""

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from app.core.config import get_settings

ALGORITHM = "HS256"


class TokenError(Exception):
    """Raised when a token is invalid, expired, or malformed."""


def create_access_token(user_id: uuid.UUID) -> str:
    """Create a signed access JWT for the given user."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.access_token_expire_minutes)

    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "type": "access",
    }

    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> uuid.UUID:
    """Decode an access JWT and return the user UUID.

    Raises TokenError if the token is invalid, expired, or not of
    type "access".
    """
    settings = get_settings()

    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[ALGORITHM],
        )
    except JWTError as exc:
        raise TokenError(f"invalid token: {exc}") from exc

    if payload.get("type") != "access":
        raise TokenError("token is not an access token")

    sub = payload.get("sub")
    if not isinstance(sub, str):
        raise TokenError("token missing subject")

    try:
        return uuid.UUID(sub)
    except ValueError as exc:
        raise TokenError(f"invalid subject: {sub}") from exc


def generate_refresh_token() -> str:
    """Generate an opaque, URL-safe refresh token.

    This is the raw value sent to the client. The server stores only
    its SHA-256 hash; the raw value is never persisted.
    """
    return secrets.token_urlsafe(48)