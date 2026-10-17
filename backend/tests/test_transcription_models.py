"""
Tests for the transcription schema.

These verify:
  - Cascade deletes propagate from user -> jobs -> transcripts -> segments
  - Unique constraints are enforced (transcript per job, segment index)
  - Enums round-trip correctly
  - Default values are applied
  - Relationships load with correct order
"""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    JobStatus,
    SourceType,
    Transcript,
    TranscriptSegment,
    TranscriptionJob,
    User,
)
from app.core.security import hash_password


pytestmark = pytest.mark.usefixtures("clean_db")


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

def _make_user(db: Session, email: str = "test@example.com") -> User:
    user = User(
        email=email,
        password_hash=hash_password("password1234"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_job(db: Session, user: User) -> TranscriptionJob:
    job = TranscriptionJob(
        user_id=user.id,
        audio_path="uploads/test.wav",
        original_filename="test.wav",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def _make_transcript(db: Session, job: TranscriptionJob) -> Transcript:
    transcript = Transcript(
        job_id=job.id,
        user_id=job.user_id,
        language="en",
        full_text="hello world",
    )
    db.add(transcript)
    db.commit()
    db.refresh(transcript)
    return transcript


def _make_segment(
    db: Session, transcript: Transcript, index: int = 0
) -> TranscriptSegment:
    segment = TranscriptSegment(
        transcript_id=transcript.id,
        segment_index=index,
        start_ms=0,
        end_ms=500,
        text="hello",
    )
    db.add(segment)
    db.commit()
    db.refresh(segment)
    return segment


# ----------------------------------------------------------------------
# Defaults
# ----------------------------------------------------------------------

def test_job_defaults(db_session: Session) -> None:
    user = _make_user(db_session)
    job = TranscriptionJob(
        user_id=user.id,
        audio_path="uploads/a.wav",
        original_filename="a.wav",
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    assert job.status == JobStatus.QUEUED
    assert job.source_type == SourceType.UPLOAD
    assert job.duration_seconds is None
    assert job.error_message is None


def test_segment_defaults(db_session: Session) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)
    transcript = _make_transcript(db_session, job)
    segment = _make_segment(db_session, transcript)

    assert segment.edited_by_user is False
    assert segment.speaker_label is None
    assert segment.confidence is None


# ----------------------------------------------------------------------
# Enum round-trip
# ----------------------------------------------------------------------

def test_status_enum_round_trip(db_session: Session) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)

    job.status = JobStatus.TRANSCRIBING
    db_session.commit()
    db_session.refresh(job)

    assert job.status == JobStatus.TRANSCRIBING


def test_source_type_enum_round_trip(db_session: Session) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)

    job.source_type = SourceType.RECORDING
    db_session.commit()
    db_session.refresh(job)

    assert job.source_type == SourceType.RECORDING


# ----------------------------------------------------------------------
# Unique constraints
# ----------------------------------------------------------------------

def test_transcript_unique_per_job(db_session: Session) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)
    _make_transcript(db_session, job)

    duplicate = Transcript(
        job_id=job.id,
        user_id=user.id,
        language="en",
        full_text="duplicate",
    )
    db_session.add(duplicate)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_segment_unique_index_per_transcript(
    db_session: Session,
) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)
    transcript = _make_transcript(db_session, job)
    _make_segment(db_session, transcript, index=0)

    duplicate = TranscriptSegment(
        transcript_id=transcript.id,
        segment_index=0,
        start_ms=1000,
        end_ms=2000,
        text="dup",
    )
    db_session.add(duplicate)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_segments_can_share_index_across_transcripts(
    db_session: Session,
) -> None:
    user = _make_user(db_session)
    job1 = _make_job(db_session, user)
    job2 = _make_job(db_session, user)
    t1 = _make_transcript(db_session, job1)
    t2 = _make_transcript(db_session, job2)

    s1 = _make_segment(db_session, t1, index=0)
    s2 = _make_segment(db_session, t2, index=0)

    assert s1.id != s2.id
    assert s1.segment_index == s2.segment_index == 0


# ----------------------------------------------------------------------
# Cascade deletes
# ----------------------------------------------------------------------

def test_delete_user_cascades_to_jobs(db_session: Session) -> None:
    user = _make_user(db_session)
    _make_job(db_session, user)
    _make_job(db_session, user)

    db_session.delete(user)
    db_session.commit()

    remaining = db_session.execute(
        select(TranscriptionJob)
    ).scalars().all()
    assert remaining == []


def test_delete_user_cascades_to_transcripts(db_session: Session) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)
    _make_transcript(db_session, job)

    db_session.delete(user)
    db_session.commit()

    remaining = db_session.execute(select(Transcript)).scalars().all()
    assert remaining == []


def test_delete_user_cascades_to_segments(db_session: Session) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)
    transcript = _make_transcript(db_session, job)
    _make_segment(db_session, transcript)

    db_session.delete(user)
    db_session.commit()

    remaining = db_session.execute(
        select(TranscriptSegment)
    ).scalars().all()
    assert remaining == []


def test_delete_job_cascades_to_transcript_and_segments(
    db_session: Session,
) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)
    transcript = _make_transcript(db_session, job)
    _make_segment(db_session, transcript)

    db_session.delete(job)
    db_session.commit()

    assert db_session.execute(select(Transcript)).scalars().all() == []
    assert db_session.execute(select(TranscriptSegment)).scalars().all() == []


# ----------------------------------------------------------------------
# Relationships
# ----------------------------------------------------------------------

def test_job_has_one_transcript_relationship(db_session: Session) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)
    transcript = _make_transcript(db_session, job)

    db_session.refresh(job)
    assert job.transcript is not None
    assert job.transcript.id == transcript.id


def test_segments_load_in_order(db_session: Session) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)
    transcript = _make_transcript(db_session, job)

    # Insert out of order: 2, 0, 1
    _make_segment(db_session, transcript, index=2)
    _make_segment(db_session, transcript, index=0)
    _make_segment(db_session, transcript, index=1)

    db_session.refresh(transcript)
    indices = [s.segment_index for s in transcript.segments]
    assert indices == [0, 1, 2]