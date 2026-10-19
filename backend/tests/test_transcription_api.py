"""
Endpoint tests for POST /transcriptions/upload.
"""

import subprocess
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app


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