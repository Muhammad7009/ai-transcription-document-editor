"""
Endpoint tests for document CRUD operations.
"""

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
    reg = client.post(
        "/auth/register",
        json={"email": "doc-test@example.com", "password": "password1234"},
    )
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


@pytest.fixture
def wav_file(tmp_path: Path) -> Path:
    import subprocess
    out = tmp_path / "test.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi",
         "-i", "sine=frequency=440:duration=1",
         "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out)],
        check=True, capture_output=True,
    )
    return out


def _complete_job_via_db(
    db_session,
    client: TestClient,
    authed_client: TestClient,
    wav_file: Path,
) -> str:
    """Create a job, force it to completed with a fake transcript.

    Uses direct DB manipulation so we don't wait for the worker.
    Returns job_id as string.
    """
    from app.models import (
        JobStatus,
        Transcript,
        TranscriptSegment,
        TranscriptionJob,
    )

    # Upload via API to create a queued job
    resp = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert resp.status_code == 201, resp.text
    job_id_str = resp.json()["id"]
    job_id = uuid.UUID(job_id_str)

    # Force completion + add transcript directly
    job = db_session.get(TranscriptionJob, job_id)
    job.status = JobStatus.COMPLETED
    job.language = "en"
    db_session.commit()

    transcript = Transcript(
        job_id=job.id,
        user_id=job.user_id,
        language="en",
        full_text="Hello. How are you?",
    )
    db_session.add(transcript)
    db_session.commit()
    db_session.refresh(transcript)

    db_session.add(TranscriptSegment(
        transcript_id=transcript.id,
        segment_index=0,
        start_ms=0,
        end_ms=1000,
        text="Hello.",
        speaker_label="SPEAKER_00",
    ))
    db_session.add(TranscriptSegment(
        transcript_id=transcript.id,
        segment_index=1,
        start_ms=1000,
        end_ms=2000,
        text="How are you?",
        speaker_label="SPEAKER_01",
    ))
    db_session.commit()

    return job_id_str


# ----------------------------------------------------------------------
# Auth
# ----------------------------------------------------------------------

def test_document_endpoints_require_auth(client: TestClient) -> None:
    assert client.get(
        "/documents/00000000-0000-0000-0000-000000000000"
    ).status_code == 401
    assert client.get(
        "/transcriptions/00000000-0000-0000-0000-000000000000/document"
    ).status_code == 401


# ----------------------------------------------------------------------
# Get or create
# ----------------------------------------------------------------------

def test_get_or_create_returns_404_for_unknown_job(
    authed_client: TestClient,
) -> None:
    resp = authed_client.get(
        "/transcriptions/00000000-0000-0000-0000-000000000000/document"
    )
    assert resp.status_code == 404


def test_get_or_create_returns_400_for_incomplete_job(
    authed_client: TestClient, wav_file: Path
) -> None:
    resp = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("test.wav", wav_file.read_bytes(), "audio/wav")},
    )
    job_id = resp.json()["id"]
    # Job is queued, not completed
    r = authed_client.get(f"/transcriptions/{job_id}/document")
    assert r.status_code == 400


def test_get_or_create_creates_document(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    job_id = _complete_job_via_db(
        db_session, authed_client, authed_client, wav_file
    )
    resp = authed_client.get(f"/transcriptions/{job_id}/document")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["transcript_id"]
    assert body["title"] == "test"  # from test.wav
    assert body["content_text"]
    assert "Hello." in body["content_text"]
    assert "How are you?" in body["content_text"]
    assert "Speaker 1" in body["content_text"]
    assert "Speaker 2" in body["content_text"]


def test_get_or_create_is_idempotent(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    job_id = _complete_job_via_db(
        db_session, authed_client, authed_client, wav_file
    )
    r1 = authed_client.get(f"/transcriptions/{job_id}/document")
    r2 = authed_client.get(f"/transcriptions/{job_id}/document")
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]


# ----------------------------------------------------------------------
# Get by ID
# ----------------------------------------------------------------------

def test_get_by_id_returns_document(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    job_id = _complete_job_via_db(
        db_session, authed_client, authed_client, wav_file
    )
    create = authed_client.get(f"/transcriptions/{job_id}/document")
    doc_id = create.json()["id"]

    resp = authed_client.get(f"/documents/{doc_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == doc_id


def test_get_by_id_404_for_other_users_document(
    authed_client: TestClient,
    db_session,
    client: TestClient,
    wav_file: Path,
) -> None:
    job_id = _complete_job_via_db(
        db_session, authed_client, authed_client, wav_file
    )
    doc_id = authed_client.get(f"/transcriptions/{job_id}/document").json()["id"]

    # Different user tries to access
    other = client.post(
        "/auth/register",
        json={"email": "other@example.com", "password": "password1234"},
    )
    other_token = other.json()["access_token"]
    resp = client.get(
        f"/documents/{doc_id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code == 404
# ----------------------------------------------------------------------
# Update (PUT)
# ----------------------------------------------------------------------

def _created_doc(
    authed_client: TestClient, db_session, wav_file: Path
) -> dict:
    """Helper: complete a job and return the created document."""
    job_id = _complete_job_via_db(
        db_session, authed_client, authed_client, wav_file
    )
    resp = authed_client.get(f"/transcriptions/{job_id}/document")
    assert resp.status_code == 200
    return resp.json()


def test_update_document_saves_content(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    doc = _created_doc(authed_client, db_session, wav_file)
    doc_id = doc["id"]

    new_json = '{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"Edited content"}]}]}'
    new_text = "Edited content"

    resp = authed_client.put(
        f"/documents/{doc_id}",
        json={
            "title": "New Title",
            "content_json": new_json,
            "content_text": new_text,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["title"] == "New Title"
    assert body["content_json"] == new_json
    assert body["content_text"] == new_text

    # Reload and verify persistence
    reloaded = authed_client.get(f"/documents/{doc_id}").json()
    assert reloaded["title"] == "New Title"
    assert reloaded["content_text"] == new_text


def test_update_document_requires_auth(client: TestClient) -> None:
    resp = client.put(
        "/documents/00000000-0000-0000-0000-000000000000",
        json={
            "title": "X",
            "content_json": '{"type":"doc"}',
            "content_text": "",
        },
    )
    assert resp.status_code == 401


def test_update_document_404_for_other_users(
    authed_client: TestClient,
    db_session,
    client: TestClient,
    wav_file: Path,
) -> None:
    doc = _created_doc(authed_client, db_session, wav_file)
    doc_id = doc["id"]

    other = client.post(
        "/auth/register",
        json={"email": "put-other@example.com", "password": "password1234"},
    )
    other_token = other.json()["access_token"]

    resp = client.put(
        f"/documents/{doc_id}",
        json={
            "title": "Hijacked",
            "content_json": '{"type":"doc"}',
            "content_text": "",
        },
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code == 404


def test_update_document_rejects_invalid_json(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    doc = _created_doc(authed_client, db_session, wav_file)
    resp = authed_client.put(
        f"/documents/{doc['id']}",
        json={
            "title": "X",
            "content_json": "not json",
            "content_text": "",
        },
    )
    assert resp.status_code == 422


def test_update_document_rejects_wrong_type(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    doc = _created_doc(authed_client, db_session, wav_file)
    resp = authed_client.put(
        f"/documents/{doc['id']}",
        json={
            "title": "X",
            "content_json": '{"type":"paragraph"}',  # not "doc"
            "content_text": "",
        },
    )
    assert resp.status_code == 422


def test_update_document_rejects_empty_title(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    doc = _created_doc(authed_client, db_session, wav_file)
    resp = authed_client.put(
        f"/documents/{doc['id']}",
        json={
            "title": "",
            "content_json": '{"type":"doc"}',
            "content_text": "",
        },
    )
    assert resp.status_code == 422
# ----------------------------------------------------------------------
# Rename (PATCH /documents/{id}) — Phase 9C-2
# ----------------------------------------------------------------------

def test_rename_document_updates_title_only(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """PATCH changes title; content_json and content_text are untouched."""
    doc = _created_doc(authed_client, db_session, wav_file)
    original_json = doc["content_json"]
    original_text = doc["content_text"]

    resp = authed_client.patch(
        f"/documents/{doc['id']}",
        json={"title": "Renamed Meeting"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["title"] == "Renamed Meeting"
    assert body["content_json"] == original_json
    assert body["content_text"] == original_text

    # Persisted — GET returns the new title
    get_resp = authed_client.get(f"/documents/{doc['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["title"] == "Renamed Meeting"


def test_rename_document_requires_auth(client: TestClient) -> None:
    resp = client.patch(
        "/documents/00000000-0000-0000-0000-000000000000",
        json={"title": "x"},
    )
    assert resp.status_code == 401


def test_rename_document_404_for_unknown(
    authed_client: TestClient,
) -> None:
    resp = authed_client.patch(
        "/documents/00000000-0000-0000-0000-000000000000",
        json={"title": "Does Not Exist"},
    )
    assert resp.status_code == 404


def test_rename_document_404_for_foreign(
    authed_client: TestClient,
    db_session,
    client: TestClient,
    wav_file: Path,
) -> None:
    """Another user cannot rename a document they don't own (404, not 403)."""
    doc = _created_doc(authed_client, db_session, wav_file)

    other = client.post(
        "/auth/register",
        json={"email": "rename-other@example.com", "password": "password1234"},
    )
    other_token = other.json()["access_token"]

    resp = client.patch(
        f"/documents/{doc['id']}",
        json={"title": "Hijacked"},
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code == 404


def test_rename_document_rejects_empty_title(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    doc = _created_doc(authed_client, db_session, wav_file)
    resp = authed_client.patch(
        f"/documents/{doc['id']}",
        json={"title": ""},
    )
    assert resp.status_code == 422  # Pydantic min_length=1


def test_rename_document_rejects_too_long_title(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    doc = _created_doc(authed_client, db_session, wav_file)
    resp = authed_client.patch(
        f"/documents/{doc['id']}",
        json={"title": "x" * 256},
    )
    assert resp.status_code == 422  # Pydantic max_length=255