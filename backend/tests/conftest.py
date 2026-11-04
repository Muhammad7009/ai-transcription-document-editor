"""
Pytest fixtures shared across the test suite.

Auth tests write real rows to MySQL — mocking the DB hides transaction
bugs. Cleanup is explicit via the `clean_db` fixture.
"""

import os

# Force huggingface_hub into offline mode for all tests.
# Uses cached model files only; skips the network verification call
# that would otherwise run on every pipeline load. Prevents the
# `test_diarize_two_speakers` test from failing when HF has a
# transient outage.
os.environ.setdefault("HF_HUB_OFFLINE", "1")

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
    """Truncate all user-scoped tables before and after the test.

    Deleting User cascades to TranscriptionJob, Transcript,
    TranscriptSegment, Document, and ExportedFile via FK CASCADE.
    RefreshToken is also cascaded but we delete it explicitly for
    safety.
    """
    _truncate(db_session)
    yield
    _truncate(db_session)


def _truncate(session: Session) -> None:
    session.execute(delete(RefreshToken))
    session.execute(delete(User))
    session.commit()