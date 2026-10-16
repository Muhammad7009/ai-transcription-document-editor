"""
Pytest fixtures shared across the test suite.

Auth tests write real rows to MySQL — mocking the DB hides transaction
bugs. Cleanup is explicit via the `clean_db` fixture.
"""

from collections.abc import Generator

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import RefreshToken, User


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session bound to the real database."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def clean_db(db_session: Session) -> Generator[None, None, None]:
    """Truncate users and refresh_tokens before and after the test."""
    _truncate(db_session)
    yield
    _truncate(db_session)


def _truncate(session: Session) -> None:
    # Delete refresh_tokens first: FK depends on users.
    session.execute(delete(RefreshToken))
    session.execute(delete(User))
    session.commit()