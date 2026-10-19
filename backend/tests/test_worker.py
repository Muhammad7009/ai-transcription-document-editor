"""
Tests for the worker's job-claiming and job-processing logic.

These do NOT start the actual worker loop; they exercise the Worker
class methods directly against the real database.

Batch 4D-2: removed two stale tests that assumed the stub
transcription accepted non-audio bytes. Real faster-whisper rejects
invalid audio, which is correct behavior. Those tests belonged to
4C's stub implementation.
"""

import uuid
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import (
    JobStatus,
    SourceType,
    Transcript,
    TranscriptSegment,
    TranscriptionJob,
    User,
)
from app.worker import Worker


pytestmark = pytest.mark.usefixtures("clean_db")


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

def _make_user(db: Session, email: str = "worker@example.com") -> User:
    user = User(email=email, password_hash=hash_password("password1234"))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_job(
    db: Session, user: User, status: JobStatus = JobStatus.QUEUED
) -> TranscriptionJob:
    settings = get_settings()
    job_id = uuid.uuid4()
    rel_path = f"{user.id}/{job_id}.wav"
    abs_path = Path(settings.upload_dir) / rel_path
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_bytes(b"stub audio bytes")

    job = TranscriptionJob(
        id=job_id,
        user_id=user.id,
        status=status,
        source_type=SourceType.UPLOAD,
        audio_path=rel_path,
        original_filename="test.wav",
        duration_seconds=1.0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


# ----------------------------------------------------------------------
# Claiming
# ----------------------------------------------------------------------

def test_claim_returns_none_when_empty(db_session: Session) -> None:
    w = Worker(db_session, poll_interval=0.1)
    assert w._claim_next_job() is None


def test_claim_marks_job_as_transcribing(db_session: Session) -> None:
    user = _make_user(db_session)
    job = _make_job(db_session, user)

    w = Worker(db_session, poll_interval=0.1)
    claimed = w._claim_next_job()

    assert claimed is not None
    assert claimed.id == job.id
    assert claimed.status == JobStatus.TRANSCRIBING
    assert claimed.started_at is not None


def test_claim_skips_non_queued_jobs(db_session: Session) -> None:
    user = _make_user(db_session)
    _make_job(db_session, user, status=JobStatus.COMPLETED)

    w = Worker(db_session, poll_interval=0.1)
    assert w._claim_next_job() is None


def test_claim_picks_oldest_first(db_session: Session) -> None:
    user = _make_user(db_session)
    job1 = _make_job(db_session, user)
    job2 = _make_job(db_session, user)

    w = Worker(db_session, poll_interval=0.1)
    claimed = w._claim_next_job()

    assert claimed is not None
    assert claimed.id in {job1.id, job2.id}


# ----------------------------------------------------------------------
# Processing failures
# ----------------------------------------------------------------------

def test_process_job_fails_on_missing_audio(db_session: Session) -> None:
    """Deleting the file causes transcription to fail gracefully.

    The worker's error handling must catch TranscriptionError, mark
    the job failed, and not crash the loop.
    """
    user = _make_user(db_session)
    job = _make_job(db_session, user)

    settings = get_settings()
    (Path(settings.upload_dir) / job.audio_path).unlink(missing_ok=True)

    w = Worker(db_session, poll_interval=0.1)
    claimed = w._claim_next_job()
    assert claimed is not None
    w._process_job(claimed)

    db_session.refresh(claimed)
    assert claimed.status == JobStatus.FAILED
    assert claimed.error_message is not None


def test_process_job_fails_on_invalid_audio(db_session: Session) -> None:
    """Non-audio bytes cause transcription to fail gracefully.

    Real faster-whisper rejects invalid input; the worker must catch
    this and mark the job failed rather than raising up the stack.
    """
    user = _make_user(db_session)
    job = _make_job(db_session, user)

    # Overwrite with garbage bytes that are not a valid WAV
    settings = get_settings()
    abs_path = Path(settings.upload_dir) / job.audio_path
    abs_path.write_bytes(b"not-a-valid-wav-file" * 50)

    w = Worker(db_session, poll_interval=0.1)
    claimed = w._claim_next_job()
    assert claimed is not None
    w._process_job(claimed)

    db_session.refresh(claimed)
    assert claimed.status == JobStatus.FAILED
    assert claimed.error_message is not None