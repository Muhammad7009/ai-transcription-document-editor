"""Integration tests for AuthService against real MySQL."""

import pytest
from sqlalchemy.orm import Session

from app.services import (
    AuthService,
    EmailAlreadyRegistered,
    InvalidCredentials,
    InvalidRefreshToken,
)


pytestmark = pytest.mark.usefixtures("clean_db")


def test_register_creates_user(db_session: Session) -> None:
    svc = AuthService(db_session)
    user = svc.register("alice@example.com", "password1234")
    assert user.email == "alice@example.com"
    assert user.password_hash != "password1234"
    assert user.is_active is True


def test_register_normalizes_email(db_session: Session) -> None:
    svc = AuthService(db_session)
    user = svc.register("  ALICE@Example.COM ", "password1234")
    assert user.email == "alice@example.com"


def test_register_duplicate_email_rejected(db_session: Session) -> None:
    svc = AuthService(db_session)
    svc.register("bob@example.com", "password1234")
    with pytest.raises(EmailAlreadyRegistered):
        svc.register("bob@example.com", "different-password")


def test_authenticate_succeeds_with_correct_password(
    db_session: Session,
) -> None:
    svc = AuthService(db_session)
    svc.register("carol@example.com", "password1234")
    user = svc.authenticate("carol@example.com", "password1234")
    assert user.email == "carol@example.com"


def test_authenticate_rejects_wrong_password(db_session: Session) -> None:
    svc = AuthService(db_session)
    svc.register("dave@example.com", "password1234")
    with pytest.raises(InvalidCredentials):
        svc.authenticate("dave@example.com", "wrong-password")


def test_authenticate_rejects_unknown_email(db_session: Session) -> None:
    svc = AuthService(db_session)
    with pytest.raises(InvalidCredentials):
        svc.authenticate("nobody@example.com", "password1234")


def test_refresh_token_round_trip(db_session: Session) -> None:
    svc = AuthService(db_session)
    user = svc.register("erin@example.com", "password1234")

    raw = svc.issue_refresh_token(user)
    assert isinstance(raw, str) and len(raw) > 40

    resolved_user = svc.consume_refresh_token(raw)
    assert resolved_user.id == user.id


def test_refresh_token_rejects_unknown(db_session: Session) -> None:
    svc = AuthService(db_session)
    with pytest.raises(InvalidRefreshToken):
        svc.consume_refresh_token("nonexistent-token")


def test_refresh_token_revocation(db_session: Session) -> None:
    svc = AuthService(db_session)
    user = svc.register("frank@example.com", "password1234")
    raw = svc.issue_refresh_token(user)

    svc.revoke_refresh_token(raw)
    with pytest.raises(InvalidRefreshToken):
        svc.consume_refresh_token(raw)


def test_refresh_token_revoke_is_idempotent(db_session: Session) -> None:
    svc = AuthService(db_session)
    user = svc.register("grace@example.com", "password1234")
    raw = svc.issue_refresh_token(user)
    svc.revoke_refresh_token(raw)
    svc.revoke_refresh_token(raw)