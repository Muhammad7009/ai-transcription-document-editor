"""
Auth business logic. No HTTP concerns.
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.jwt import generate_refresh_token
from app.core.security import hash_password, verify_password
from app.core.token_hash import hash_refresh_token
from app.models import RefreshToken, User


class AuthError(Exception):
    """Base class for auth-layer errors."""


class EmailAlreadyRegistered(AuthError):
    """Raised when registering an email that already exists."""


class InvalidCredentials(AuthError):
    """Raised when login credentials don't match."""


class InvalidRefreshToken(AuthError):
    """Raised when a refresh token is missing, expired, or revoked."""


def _utcnow_naive() -> datetime:
    """Current UTC time as a naive datetime.

    MySQL DATETIME columns store no timezone. We store UTC and strip
    tzinfo before persisting so comparisons are consistent.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuthService:
    """Encapsulates user registration, login, and session lifecycle."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(self, email: str, password: str) -> User:
        """Create a new user. Raises EmailAlreadyRegistered if taken."""
        normalized_email = email.strip().lower()

        existing = self.db.execute(
            select(User).where(User.email == normalized_email)
        ).scalar_one_or_none()

        if existing is not None:
            raise EmailAlreadyRegistered(normalized_email)

        user = User(
            email=normalized_email,
            password_hash=hash_password(password),
        )
        self.db.add(user)

        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise EmailAlreadyRegistered(normalized_email) from exc

        self.db.refresh(user)
        return user

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------

    def authenticate(self, email: str, password: str) -> User:
        """Return the User if credentials match. Raises InvalidCredentials."""
        normalized_email = email.strip().lower()

        user = self.db.execute(
            select(User).where(User.email == normalized_email)
        ).scalar_one_or_none()

        if user is None or not verify_password(password, user.password_hash):
            raise InvalidCredentials()

        if not user.is_active:
            raise InvalidCredentials()

        return user

    # ------------------------------------------------------------------
    # Refresh tokens
    # ------------------------------------------------------------------

    def issue_refresh_token(
        self,
        user: User,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> str:
        """Create a refresh token row and return the raw token."""
        settings = get_settings()
        raw_token = generate_refresh_token()
        token_hash = hash_refresh_token(raw_token)

        expires_at = _utcnow_naive() + timedelta(
            days=settings.refresh_token_expire_days
        )

        record = RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        self.db.add(record)
        self.db.commit()

        return raw_token

    def consume_refresh_token(self, raw_token: str) -> User:
        """Validate a refresh token and return its user.

        Does NOT revoke the token. The caller rotates it.
        Raises InvalidRefreshToken on any failure.
        """
        token_hash = hash_refresh_token(raw_token)

        record = self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash
            )
        ).scalar_one_or_none()

        if record is None:
            raise InvalidRefreshToken("not found")
        if record.revoked_at is not None:
            raise InvalidRefreshToken("revoked")
        if record.expires_at < _utcnow_naive():
            raise InvalidRefreshToken("expired")

        user = self.db.get(User, record.user_id)
        if user is None or not user.is_active:
            raise InvalidRefreshToken("user unavailable")

        return user

    def revoke_refresh_token(self, raw_token: str) -> None:
        """Mark a refresh token revoked. Idempotent."""
        token_hash = hash_refresh_token(raw_token)

        record = self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash
            )
        ).scalar_one_or_none()

        if record is not None and record.revoked_at is None:
            record.revoked_at = _utcnow_naive()
            self.db.commit()