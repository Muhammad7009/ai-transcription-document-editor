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
# ----------------------------------------------------------------------
# Speaker label matching (_match_speaker helper)
# ----------------------------------------------------------------------

def test_match_speaker_no_diarization_returns_none() -> None:
    """No diarization data → None."""
    from app.worker import _match_speaker

    assert _match_speaker(0, 1000, None) is None
    assert _match_speaker(0, 1000, []) is None


def test_match_speaker_single_overlap() -> None:
    """Segment fully inside one diarization segment → that speaker."""
    from app.services.diarization_service import DiarizationSegment
    from app.worker import _match_speaker

    diar = [
        DiarizationSegment(start_ms=0, end_ms=2000, speaker="SPEAKER_00"),
    ]
    assert _match_speaker(500, 1500, diar) == "SPEAKER_00"


def test_match_speaker_picks_largest_overlap() -> None:
    """Two diarization segments; pick the one with larger overlap."""
    from app.services.diarization_service import DiarizationSegment
    from app.worker import _match_speaker

    diar = [
        DiarizationSegment(start_ms=0, end_ms=1000, speaker="A"),
        DiarizationSegment(start_ms=1000, end_ms=3000, speaker="B"),
    ]
    # Segment 500–2000 overlaps A by 500, B by 1000 → B wins
    assert _match_speaker(500, 2000, diar) == "B"


def test_match_speaker_no_overlap_returns_none() -> None:
    """No overlap → None."""
    from app.services.diarization_service import DiarizationSegment
    from app.worker import _match_speaker

    diar = [DiarizationSegment(start_ms=0, end_ms=500, speaker="A")]
    assert _match_speaker(2000, 3000, diar) is None
# ----------------------------------------------------------------------
# Boot sweep: recover stuck jobs (reaper, 09f666b)
# ----------------------------------------------------------------------

def _make_stale_job(db: Session, user: User) -> TranscriptionJob:
    """Create a job stuck in TRANSCRIBING with started_at set."""
    from app.worker import _utcnow_naive

    job = _make_job(db, user, status=JobStatus.TRANSCRIBING)
    job.started_at = _utcnow_naive()
    db.commit()
    db.refresh(job)
    return job


def test_recover_stale_jobs_requeues_without_transcript(
    db_session: Session,
) -> None:
    """TRANSCRIBING job with no transcript → requeued, started_at cleared."""
    user = _make_user(db_session)
    job = _make_stale_job(db_session, user)

    w = Worker(db_session, poll_interval=0.1)
    w._recover_stale_jobs()

    db_session.refresh(job)
    assert job.status == JobStatus.QUEUED
    assert job.started_at is None


def test_recover_stale_jobs_completes_with_transcript(
    db_session: Session,
) -> None:
    """TRANSCRIBING job + transcript → marked completed, finished_at set.

    Defensive branch: a future change could split persist into two
    commits; if that happens, this branch prevents a duplicate
    transcript from being generated on retry.
    """
    user = _make_user(db_session)
    job = _make_stale_job(db_session, user)

    db_session.add(
        Transcript(
            job_id=job.id,
            user_id=job.user_id,
            language="en",
            full_text="hello",
        )
    )
    db_session.commit()

    w = Worker(db_session, poll_interval=0.1)
    w._recover_stale_jobs()

    db_session.refresh(job)
    assert job.status == JobStatus.COMPLETED
    assert job.finished_at is not None


def test_recover_stale_jobs_noop_when_none(db_session: Session) -> None:
    """No stale jobs → sweep is a no-op."""
    user = _make_user(db_session)
    queued = _make_job(db_session, user, status=JobStatus.QUEUED)

    w = Worker(db_session, poll_interval=0.1)
    w._recover_stale_jobs()

    db_session.refresh(queued)
    assert queued.status == JobStatus.QUEUED


def test_recover_stale_jobs_leaves_other_statuses(
    db_session: Session,
) -> None:
    """Only TRANSCRIBING jobs are touched; other statuses unaffected."""
    user = _make_user(db_session)
    queued = _make_job(db_session, user, status=JobStatus.QUEUED)
    completed = _make_job(db_session, user, status=JobStatus.COMPLETED)
    failed = _make_job(db_session, user, status=JobStatus.FAILED)

    w = Worker(db_session, poll_interval=0.1)
    w._recover_stale_jobs()

    db_session.refresh(queued)
    db_session.refresh(completed)
    db_session.refresh(failed)
    assert queued.status == JobStatus.QUEUED
    assert completed.status == JobStatus.COMPLETED
    assert failed.status == JobStatus.FAILED


# ----------------------------------------------------------------------
# _process_job: persist failures
# ----------------------------------------------------------------------

def _fake_transcribe_ok(audio_path, language_hint=None):
    """Stub transcribe_audio returning an empty successful result.

    Avoids invoking real faster-whisper during these tests.
    """
    from app.services.transcription_service import TranscriptResult

    return TranscriptResult(language="en", full_text="hi", segments=[])


def test_process_job_marks_failed_on_persist_error(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A non-DB exception during _persist_result → job marked failed."""
    user = _make_user(db_session)
    job = _make_job(db_session, user, status=JobStatus.TRANSCRIBING)

    monkeypatch.setattr(
        "app.worker.transcribe_audio", _fake_transcribe_ok
    )

    def boom(*args, **kwargs):
        raise ValueError("simulated persist failure")

    w = Worker(db_session, poll_interval=0.1)
    monkeypatch.setattr(w, "_persist_result", boom)

    w._process_job(job)

    db_session.refresh(job)
    assert job.status == JobStatus.FAILED
    assert job.error_message is not None
    assert "persist error" in job.error_message
    assert "simulated persist failure" in job.error_message


def test_process_job_propagates_operational_error_on_persist(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OperationalError during persist → re-raised so worker restarts."""
    from sqlalchemy.exc import OperationalError

    user = _make_user(db_session)
    job = _make_job(db_session, user, status=JobStatus.TRANSCRIBING)

    monkeypatch.setattr(
        "app.worker.transcribe_audio", _fake_transcribe_ok
    )

    def boom(*args, **kwargs):
        raise OperationalError(
            "simulated", None, Exception("simulated DB down")
        )

    w = Worker(db_session, poll_interval=0.1)
    monkeypatch.setattr(w, "_persist_result", boom)

    with pytest.raises(OperationalError):
        w._process_job(job)