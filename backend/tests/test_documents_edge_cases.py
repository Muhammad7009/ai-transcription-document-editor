"""
Edge-case tests for document operations.

Covers:
  - Long content (near MySQL LONGTEXT limits)
  - Concurrent saves (last-writer-wins)
  - XSS payloads are stored as text (not interpreted)
  - Empty content is allowed (user deletes everything)
"""

import json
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
        json={"email": "edge@example.com", "password": "password1234"},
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


def _create_doc(
    authed_client: TestClient, db_session, wav_file: Path
) -> dict:
    """Helper: complete a job and return the created document."""
    from app.models import (
        JobStatus,
        Transcript,
        TranscriptSegment,
        TranscriptionJob,
    )

    resp = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("edge.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert resp.status_code == 201
    job_id = uuid.UUID(resp.json()["id"])

    job = db_session.get(TranscriptionJob, job_id)
    job.status = JobStatus.COMPLETED
    job.language = "en"
    db_session.commit()

    transcript = Transcript(
        job_id=job.id, user_id=job.user_id, language="en", full_text="test"
    )
    db_session.add(transcript)
    db_session.commit()
    db_session.refresh(transcript)

    db_session.add(TranscriptSegment(
        transcript_id=transcript.id, segment_index=0,
        start_ms=0, end_ms=1000, text="test",
    ))
    db_session.commit()

    doc_resp = authed_client.get(f"/transcriptions/{job_id}/document")
    assert doc_resp.status_code == 200
    return doc_resp.json()


# ----------------------------------------------------------------------
# Long content
# ----------------------------------------------------------------------

def test_update_with_long_content(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    """Save a document with ~500 KB of JSON content."""
    doc = _create_doc(authed_client, db_session, wav_file)

    # ~500 KB of text (roughly 8-10 hours of speech)
    long_text = "word " * 100_000
    content = {
        "type": "doc",
        "content": [{
            "type": "paragraph",
            "content": [{"type": "text", "text": long_text}],
        }],
    }
    content_json = json.dumps(content)

    resp = authed_client.put(
        f"/documents/{doc['id']}",
        json={
            "title": "Long Doc",
            "content_json": content_json,
            "content_text": long_text,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["title"] == "Long Doc"

    # Verify persistence
    reload = authed_client.get(f"/documents/{doc['id']}")
    assert len(reload.json()["content_text"]) == len(long_text)


# ----------------------------------------------------------------------
# Concurrent saves (last-writer-wins)
# ----------------------------------------------------------------------

def test_concurrent_saves_last_writer_wins(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    """Two rapid saves: second overwrites first (no conflict error).

    MVP behavior. A future version could add optimistic concurrency
    with a version column, but that's out of scope for now.
    """
    doc = _create_doc(authed_client, db_session, wav_file)

    save1 = authed_client.put(
        f"/documents/{doc['id']}",
        json={
            "title": "First Save",
            "content_json": '{"type":"doc","content":[]}',
            "content_text": "first",
        },
    )
    assert save1.status_code == 200

    save2 = authed_client.put(
        f"/documents/{doc['id']}",
        json={
            "title": "Second Save",
            "content_json": '{"type":"doc","content":[]}',
            "content_text": "second",
        },
    )
    assert save2.status_code == 200

    reload = authed_client.get(f"/documents/{doc['id']}").json()
    assert reload["title"] == "Second Save"
    assert reload["content_text"] == "second"


# ----------------------------------------------------------------------
# XSS payloads are stored as text
# ----------------------------------------------------------------------

def test_xss_payload_stored_as_text(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    """A malicious-looking text is stored verbatim; Tiptap will
    escape it during rendering."""
    doc = _create_doc(authed_client, db_session, wav_file)

    xss_text = '<script>alert("xss")</script>'
    content = {
        "type": "doc",
        "content": [{
            "type": "paragraph",
            "content": [{"type": "text", "text": xss_text}],
        }],
    }

    resp = authed_client.put(
        f"/documents/{doc['id']}",
        json={
            "title": "XSS Test",
            "content_json": json.dumps(content),
            "content_text": xss_text,
        },
    )
    assert resp.status_code == 200

    reload = authed_client.get(f"/documents/{doc['id']}").json()
    # Backend stores raw text; frontend escapes on render.
    assert xss_text in reload["content_text"]
    # No literal HTML executed at rest — verify JSON is well-formed
    parsed = json.loads(reload["content_json"])
    assert parsed["type"] == "doc"


# ----------------------------------------------------------------------
# Empty content
# ----------------------------------------------------------------------

def test_update_to_empty_content(
    authed_client: TestClient,
    db_session,
    wav_file: Path,
) -> None:
    """User can delete all content; empty document is valid."""
    doc = _create_doc(authed_client, db_session, wav_file)

    resp = authed_client.put(
        f"/documents/{doc['id']}",
        json={
            "title": "Empty Now",
            "content_json": '{"type":"doc","content":[]}',
            "content_text": "",
        },
    )
    assert resp.status_code == 200

    reload = authed_client.get(f"/documents/{doc['id']}").json()
    assert reload["title"] == "Empty Now"
    assert reload["content_text"] == ""