"""
Endpoint tests for POST /transcriptions/upload.
"""

import subprocess
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from app.main import app

from sqlalchemy import select
pytestmark = pytest.mark.usefixtures("clean_db")


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def authed_client(client: TestClient) -> TestClient:
    """Register a fresh user and attach an Authorization header."""
    reg = client.post(
        "/auth/register",
        json={"email": "upload@example.com", "password": "password1234"},
    )
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


@pytest.fixture
def wav_file(tmp_path: Path) -> Path:
    out = tmp_path / "test.wav"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", "sine=frequency=440:duration=1",
            "-ar", "16000",
            "-ac", "1",
            "-c:a", "pcm_s16le",
            str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out


# ----------------------------------------------------------------------
# Auth
# ----------------------------------------------------------------------

def test_upload_requires_auth(client: TestClient, wav_file: Path) -> None:
    response = client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert response.status_code == 401


# ----------------------------------------------------------------------
# Success
# ----------------------------------------------------------------------

def test_upload_valid_wav(authed_client: TestClient, wav_file: Path) -> None:
    response = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "queued"
    assert body["source_type"] == "upload"
    assert body["original_filename"] == "test.wav"
    assert body["duration_seconds"] is not None
    assert 0.9 <= body["duration_seconds"] <= 1.1


# ----------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------

def test_upload_rejects_non_audio(authed_client: TestClient) -> None:
    response = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("fake.wav", b"not audio at all", "audio/wav")},
    )
    assert response.status_code == 415


def test_upload_rejects_empty(authed_client: TestClient) -> None:
    response = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("empty.wav", b"", "audio/wav")},
    )
    assert response.status_code == 400


def test_upload_creates_job(authed_client: TestClient, wav_file: Path) -> None:
    response = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert response.status_code == 201
    job_id = response.json()["id"]

    # id must be a valid UUID string
    uuid.UUID(job_id)
def test_get_job_requires_auth(client: TestClient, wav_file: Path) -> None:
    """GET /transcriptions/{id} requires authentication."""
    response = client.get("/transcriptions/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 401


def test_get_job_returns_own_job(
    authed_client: TestClient, wav_file: Path
) -> None:
    """GET /transcriptions/{id} returns the job if it belongs to the caller."""
    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    job_id = upload.json()["id"]

    response = authed_client.get(f"/transcriptions/{job_id}")
    assert response.status_code == 200
    assert response.json()["id"] == job_id


def test_get_job_404_for_other_users_job(
    authed_client: TestClient, wav_file: Path, client: TestClient
) -> None:
    """GET /transcriptions/{id} returns 404 (not 403) for foreign jobs.

    This prevents probing for job existence.
    """
    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    job_id = upload.json()["id"]

    # Register a different user
    other_reg = client.post(
        "/auth/register",
        json={"email": "other@example.com", "password": "password1234"},
    )
    other_token = other_reg.json()["access_token"]

    response = client.get(
        f"/transcriptions/{job_id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert response.status_code == 404


def test_get_job_404_for_nonexistent(authed_client: TestClient) -> None:
    """GET /transcriptions/{id} returns 404 for random UUIDs."""
    response = authed_client.get(
        "/transcriptions/12345678-1234-1234-1234-123456789012"
    )
    assert response.status_code == 404
def test_list_jobs_empty(authed_client: TestClient) -> None:
    """A fresh user has no jobs."""
    response = authed_client.get("/transcriptions")
    assert response.status_code == 200
    assert response.json() == []


def test_list_jobs_returns_own_jobs_only(
    authed_client: TestClient, wav_file: Path, client: TestClient
) -> None:
    """List returns only the caller's jobs."""
    # Caller uploads 2 jobs
    for i in range(2):
        authed_client.post(
            "/transcriptions/upload",
            files={
                "file": (
                    f"test-{i}.wav",
                    wav_file.read_bytes(),
                    "audio/wav",
                )
            },
        )

    # Another user uploads 1 job
    other = client.post(
        "/auth/register",
        json={"email": "list-other@example.com", "password": "password1234"},
    )
    other_token = other.json()["access_token"]
    client.post(
        "/transcriptions/upload",
        files={"file": ("other.wav", wav_file.read_bytes(), "audio/wav")},
        headers={"Authorization": f"Bearer {other_token}"},
    )

    response = authed_client.get("/transcriptions")
    assert response.status_code == 200
    jobs = response.json()
    assert len(jobs) == 2
    for job in jobs:
        assert job["original_filename"].startswith("test-")


def test_transcript_endpoint_requires_auth(client: TestClient) -> None:
    response = client.get(
        "/transcriptions/00000000-0000-0000-0000-000000000000/transcript"
    )
    assert response.status_code == 401


def test_transcript_endpoint_404_for_unfinished_job(
    authed_client: TestClient, wav_file: Path
) -> None:
    """A queued job has no transcript yet → 404."""
    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    job_id = upload.json()["id"]

    # Immediately request transcript before worker processes
    response = authed_client.get(f"/transcriptions/{job_id}/transcript")
    assert response.status_code == 404
# ----------------------------------------------------------------------
# Delete (Phase 9A)
# ----------------------------------------------------------------------

def test_delete_requires_auth(client: TestClient) -> None:
    """DELETE /transcriptions/{id} requires authentication."""
    response = client.delete(
        "/transcriptions/00000000-0000-0000-0000-000000000000"
    )
    assert response.status_code == 401


def test_delete_queued_job_204(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """Deleting a queued job returns 204 and removes the audio file."""
    from app.core.config import get_settings
    from app.models import TranscriptionJob

    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert upload.status_code == 201
    job_id = uuid.UUID(upload.json()["id"])

    # Capture the audio file path before deleting
    audio_rel_path = db_session.execute(
        select(TranscriptionJob.audio_path).where(
            TranscriptionJob.id == job_id
        )
    ).scalar_one()
    audio_abs_path = Path(get_settings().upload_dir) / audio_rel_path
    assert audio_abs_path.exists()

    response = authed_client.delete(f"/transcriptions/{job_id}")
    assert response.status_code == 204
    db_session.rollback()

    # Job row gone
    assert (
        db_session.execute(
            select(TranscriptionJob).where(TranscriptionJob.id == job_id)
        ).scalar_one_or_none()
        is None
    )
    # Audio file gone
    assert not audio_abs_path.exists()


def test_delete_own_job_cascades_all(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """Deleting a fully-populated job removes rows in all 5 tables and
    unlinks both the audio and export files."""
    from app.core.config import get_settings
    from app.models import (
        Document,
        ExportedFile,
        JobStatus,
        Transcript,
        TranscriptSegment,
        TranscriptionJob,
    )

    # --- Upload a job ---
    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert upload.status_code == 201
    job_id = uuid.UUID(upload.json()["id"])

    # --- Complete job + transcript + segments ---
    job = db_session.get(TranscriptionJob, job_id)
    job.status = JobStatus.COMPLETED
    job.language = "en"
    db_session.commit()

    transcript = Transcript(
        job_id=job.id,
        user_id=job.user_id,
        language="en",
        full_text="Hello. World.",
    )
    db_session.add(transcript)
    db_session.commit()
    db_session.refresh(transcript)
    transcript_id = transcript.id

    db_session.add(
        TranscriptSegment(
            transcript_id=transcript_id,
            segment_index=0,
            start_ms=0,
            end_ms=1000,
            text="Hello.",
            speaker_label="SPEAKER_00",
        )
    )
    db_session.add(
        TranscriptSegment(
            transcript_id=transcript_id,
            segment_index=1,
            start_ms=1000,
            end_ms=2000,
            text="World.",
            speaker_label="SPEAKER_01",
        )
    )
    db_session.commit()

    # --- Open document (creates Document via projection) ---
    doc_resp = authed_client.get(f"/transcriptions/{job_id}/document")
    assert doc_resp.status_code == 200
    doc_id = uuid.UUID(doc_resp.json()["id"])

    # --- Create an export so the cascade reaches exported_files ---
    export_resp = authed_client.post(
        f"/documents/{doc_id}/export",
        json={"format": "txt"},
    )
    assert export_resp.status_code == 201
    export_id = uuid.UUID(export_resp.json()["id"])

    # --- Capture file paths before delete ---
    settings = get_settings()
    audio_rel_path = db_session.execute(
        select(TranscriptionJob.audio_path).where(
            TranscriptionJob.id == job_id
        )
    ).scalar_one()
    export_rel_path = db_session.execute(
        select(ExportedFile.file_path).where(
            ExportedFile.id == export_id
        )
    ).scalar_one()

    audio_abs_path = Path(settings.upload_dir) / audio_rel_path
    export_abs_path = Path(settings.export_dir) / export_rel_path
    assert audio_abs_path.exists()
    assert export_abs_path.exists()

    # --- DELETE ---
    response = authed_client.delete(f"/transcriptions/{job_id}")
    assert response.status_code == 204
    db_session.rollback()

    # --- All 5 tables' rows are gone ---
    assert (
        db_session.execute(
            select(TranscriptionJob).where(TranscriptionJob.id == job_id)
        ).scalar_one_or_none()
        is None
    )
    assert (
        db_session.execute(
            select(Transcript).where(Transcript.id == transcript_id)
        ).scalar_one_or_none()
        is None
    )
    assert (
        db_session.execute(
            select(TranscriptSegment).where(
                TranscriptSegment.transcript_id == transcript_id
            )
        )
        .scalars()
        .all()
        == []
    )
    assert (
        db_session.execute(
            select(Document).where(Document.id == doc_id)
        ).scalar_one_or_none()
        is None
    )
    assert (
        db_session.execute(
            select(ExportedFile).where(ExportedFile.id == export_id)
        ).scalar_one_or_none()
        is None
    )

    # --- Files gone from disk ---
    assert not audio_abs_path.exists()
    assert not export_abs_path.exists()


def test_delete_foreign_job_404(
    authed_client: TestClient, wav_file: Path, client: TestClient
) -> None:
    """A second user cannot delete the first user's job (404, not 403)."""
    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    job_id = upload.json()["id"]

    other_reg = client.post(
        "/auth/register",
        json={"email": "del-other@example.com", "password": "password1234"},
    )
    other_token = other_reg.json()["access_token"]

    response = client.delete(
        f"/transcriptions/{job_id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert response.status_code == 404


def test_delete_unknown_job_404(authed_client: TestClient) -> None:
    """DELETE on a random UUID returns 404."""
    response = authed_client.delete(
        "/transcriptions/12345678-1234-1234-1234-123456789012"
    )
    assert response.status_code == 404
# ----------------------------------------------------------------------
# document_id on job responses (Phase 9C-1)
# ----------------------------------------------------------------------

def test_job_response_document_id_is_none_without_document(
    authed_client: TestClient, wav_file: Path
) -> None:
    """A fresh job has no document yet — document_id is None."""
    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert upload.status_code == 201
    job_id = upload.json()["id"]

    # Upload response itself
    assert upload.json()["document_id"] is None

    # get_job
    get_resp = authed_client.get(f"/transcriptions/{job_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["document_id"] is None

    # list_jobs
    list_resp = authed_client.get("/transcriptions")
    assert list_resp.status_code == 200
    assert list_resp.json()[0]["document_id"] is None


def test_job_response_document_id_populated_after_document_created(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """After a document is opened/created, document_id appears in job responses."""
    from app.models import (
        JobStatus,
        Transcript,
        TranscriptSegment,
        TranscriptionJob,
    )

    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    job_id = uuid.UUID(upload.json()["id"])

    job = db_session.get(TranscriptionJob, job_id)
    job.status = JobStatus.COMPLETED
    job.language = "en"
    db_session.commit()

    transcript = Transcript(
        job_id=job.id, user_id=job.user_id,
        language="en", full_text="Hello.",
    )
    db_session.add(transcript)
    db_session.commit()
    db_session.refresh(transcript)

    db_session.add(TranscriptSegment(
        transcript_id=transcript.id, segment_index=0,
        start_ms=0, end_ms=1000, text="Hello.", speaker_label=None,
    ))
    db_session.commit()

    # Open the document (creates it via projection)
    doc_resp = authed_client.get(f"/transcriptions/{job_id}/document")
    assert doc_resp.status_code == 200
    doc_id = doc_resp.json()["id"]

    # get_job now includes document_id
    get_resp = authed_client.get(f"/transcriptions/{job_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["document_id"] == doc_id

    # list_jobs also includes it
    list_resp = authed_client.get("/transcriptions")
    assert list_resp.status_code == 200
    assert list_resp.json()[0]["document_id"] == doc_id
def test_job_response_document_title_is_none_without_document(
    authed_client: TestClient, wav_file: Path
) -> None:
    """A fresh job has no document — document_title is None."""
    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert upload.status_code == 201
    assert upload.json()["document_title"] is None

    job_id = upload.json()["id"]
    get_resp = authed_client.get(f"/transcriptions/{job_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["document_title"] is None


def test_job_response_document_title_populated_after_document_created(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """After a document exists, document_title reflects its title."""
    from app.models import (
        JobStatus,
        Transcript,
        TranscriptSegment,
        TranscriptionJob,
    )

    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    job_id = uuid.UUID(upload.json()["id"])

    job = db_session.get(TranscriptionJob, job_id)
    job.status = JobStatus.COMPLETED
    job.language = "en"
    db_session.commit()

    transcript = Transcript(
        job_id=job.id, user_id=job.user_id,
        language="en", full_text="Hello.",
    )
    db_session.add(transcript)
    db_session.commit()
    db_session.refresh(transcript)

    db_session.add(TranscriptSegment(
        transcript_id=transcript.id, segment_index=0,
        start_ms=0, end_ms=1000, text="Hello.", speaker_label=None,
    ))
    db_session.commit()

    # Creating a document auto-derives a title from the filename ("test")
    doc_resp = authed_client.get(f"/transcriptions/{job_id}/document")
    assert doc_resp.status_code == 200
    expected_title = doc_resp.json()["title"]
    assert expected_title  # sanity

    get_resp = authed_client.get(f"/transcriptions/{job_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["document_title"] == expected_title

    list_resp = authed_client.get("/transcriptions")
    assert list_resp.status_code == 200
    assert list_resp.json()[0]["document_title"] == expected_title


def test_job_response_document_title_reflects_rename(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """After PATCH /documents/{id}, document_title in job response updates."""
    from app.models import (
        JobStatus,
        Transcript,
        TranscriptSegment,
        TranscriptionJob,
    )

    upload = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    job_id = uuid.UUID(upload.json()["id"])

    job = db_session.get(TranscriptionJob, job_id)
    job.status = JobStatus.COMPLETED
    job.language = "en"
    db_session.commit()

    transcript = Transcript(
        job_id=job.id, user_id=job.user_id,
        language="en", full_text="Hello.",
    )
    db_session.add(transcript)
    db_session.commit()
    db_session.refresh(transcript)
    db_session.add(TranscriptSegment(
        transcript_id=transcript.id, segment_index=0,
        start_ms=0, end_ms=1000, text="Hello.", speaker_label=None,
    ))
    db_session.commit()

    doc_resp = authed_client.get(f"/transcriptions/{job_id}/document")
    doc_id = doc_resp.json()["id"]

    # Rename via PATCH
    patch_resp = authed_client.patch(
        f"/documents/{doc_id}", json={"title": "Renamed Title"}
    )
    assert patch_resp.status_code == 200

    # Job response reflects the new title
    get_resp = authed_client.get(f"/transcriptions/{job_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["document_title"] == "Renamed Title"