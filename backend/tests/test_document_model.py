"""
Tests for the Document model and its relationships to User and
Transcript.

Verifies:
  - Defaults and required fields
  - Unique constraint: one Document per Transcript
  - Cascade: deleting User/Transcript deletes Document
"""

import json

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    Document,
    JobStatus,
    SourceType,
    Transcript,
    TranscriptionJob,
    User,
)


pytestmark = pytest.mark.usefixtures("clean_db")


def _make_user(db: Session, email: str = "doc@example.com") -> User:
    user = User(email=email, password_hash=hash_password("password1234"))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_transcript(db: Session, user: User) -> Transcript:
    job = TranscriptionJob(
        user_id=user.id,
        audio_path="uploads/test.wav",
        original_filename="test.wav",
        status=JobStatus.COMPLETED,
        source_type=SourceType.UPLOAD,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    transcript = Transcript(
        job_id=job.id,
        user_id=user.id,
        language="en",
        full_text="hello world",
    )
    db.add(transcript)
    db.commit()
    db.refresh(transcript)
    return transcript


def _make_document(
    db: Session, user: User, transcript: Transcript, title: str = "Test Doc"
) -> Document:
    doc = Document(
        user_id=user.id,
        transcript_id=transcript.id,
        title=title,
        content_json=json.dumps({"type": "doc", "content": []}),
        content_text="",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def test_create_document(db_session: Session) -> None:
    user = _make_user(db_session)
    transcript = _make_transcript(db_session, user)

    doc = Document(
        user_id=user.id,
        transcript_id=transcript.id,
        title="My Meeting",
        content_json=json.dumps({"type": "doc", "content": []}),
        content_text="Hello world",
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)

    assert doc.id is not None
    assert doc.title == "My Meeting"
    assert doc.content_text == "Hello world"
    assert doc.created_at is not None
    assert doc.updated_at is not None


def test_one_document_per_transcript(db_session: Session) -> None:
    user = _make_user(db_session)
    transcript = _make_transcript(db_session, user)
    _make_document(db_session, user, transcript, title="First")

    duplicate = Document(
        user_id=user.id,
        transcript_id=transcript.id,
        title="Second",
        content_json="{}",
        content_text="",
    )
    db_session.add(duplicate)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_delete_user_cascades_to_documents(db_session: Session) -> None:
    user = _make_user(db_session)
    transcript = _make_transcript(db_session, user)
    _make_document(db_session, user, transcript)

    db_session.delete(user)
    db_session.commit()

    remaining = db_session.execute(select(Document)).scalars().all()
    assert remaining == []


def test_delete_transcript_cascades_to_document(db_session: Session) -> None:
    user = _make_user(db_session)
    transcript = _make_transcript(db_session, user)
    _make_document(db_session, user, transcript)

    db_session.delete(transcript)
    db_session.commit()

    remaining = db_session.execute(select(Document)).scalars().all()
    assert remaining == []


def test_content_text_can_be_empty_string(db_session: Session) -> None:
    """Empty content_text is valid (e.g., a freshly projected empty doc)."""
    user = _make_user(db_session)
    transcript = _make_transcript(db_session, user)

    doc = _make_document(db_session, user, transcript, title="Empty")
    assert doc.content_text == ""


def test_title_max_length_not_enforced_at_orm(db_session: Session) -> None:
    """String(255) truncation happens at DB insert; we don't test the
    truncation explicitly, but 255-char title inserts cleanly."""
    user = _make_user(db_session)
    transcript = _make_transcript(db_session, user)

    long_title = "x" * 255
    doc = _make_document(db_session, user, transcript, title=long_title)
    assert len(doc.title) == 255