"""
Endpoint tests for the export system (TXT, DOCX, PDF).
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
        json={"email": "export@example.com", "password": "password1234"},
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
    """Complete a job and return the created document."""
    from app.models import (
        JobStatus,
        Transcript,
        TranscriptSegment,
        TranscriptionJob,
    )

    resp = authed_client.post(
        "/transcriptions/upload",
        files={"file": ("export.wav", wav_file.read_bytes(), "audio/wav")},
    )
    assert resp.status_code == 201
    job_id = uuid.UUID(resp.json()["id"])

    job = db_session.get(TranscriptionJob, job_id)
    job.status = JobStatus.COMPLETED
    job.language = "en"
    db_session.commit()

    transcript = Transcript(
        job_id=job.id, user_id=job.user_id,
        language="en", full_text="Hello. World.",
    )
    db_session.add(transcript)
    db_session.commit()
    db_session.refresh(transcript)

    db_session.add(TranscriptSegment(
        transcript_id=transcript.id, segment_index=0,
        start_ms=0, end_ms=1000, text="Hello.",
        speaker_label="SPEAKER_00",
    ))
    db_session.add(TranscriptSegment(
        transcript_id=transcript.id, segment_index=1,
        start_ms=1000, end_ms=2000, text="World.",
        speaker_label="SPEAKER_01",
    ))
    db_session.commit()

    doc_resp = authed_client.get(f"/transcriptions/{job_id}/document")
    assert doc_resp.status_code == 200
    return doc_resp.json()


# ----------------------------------------------------------------------
# Auth
# ----------------------------------------------------------------------

def test_export_requires_auth(client: TestClient) -> None:
    assert client.post(
        "/documents/00000000-0000-0000-0000-000000000000/export",
        json={"format": "txt"},
    ).status_code == 401


# ----------------------------------------------------------------------
# Create export
# ----------------------------------------------------------------------

def test_export_txt_succeeds(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    doc = _create_doc(authed_client, db_session, wav_file)
    resp = authed_client.post(
        f"/documents/{doc['id']}/export",
        json={"format": "txt"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["format"] == "txt"
    assert body["file_size_bytes"] > 0
    assert body["original_title"] == "export"  # from filename
    assert body["download_url"].startswith("/documents/")


def test_export_unsupported_format_returns_400(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    doc = _create_doc(authed_client, db_session, wav_file)
    resp = authed_client.post(
        f"/documents/{doc['id']}/export",
        json={"format": "xyz"},  # permanently unsupported
    )
    assert resp.status_code == 400
    assert "not yet supported" in resp.json()["detail"]


def test_export_404_for_unknown_document(
    authed_client: TestClient,
) -> None:
    resp = authed_client.post(
        "/documents/00000000-0000-0000-0000-000000000000/export",
        json={"format": "txt"},
    )
    assert resp.status_code == 404


def test_export_404_for_foreign_document(
    authed_client: TestClient,
    db_session,
    client: TestClient,
    wav_file: Path,
) -> None:
    doc = _create_doc(authed_client, db_session, wav_file)

    other = client.post(
        "/auth/register",
        json={"email": "foreign@example.com", "password": "password1234"},
    )
    other_token = other.json()["access_token"]

    resp = client.post(
        f"/documents/{doc['id']}/export",
        json={"format": "txt"},
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code == 404


# ----------------------------------------------------------------------
# List exports
# ----------------------------------------------------------------------

def test_list_exports_empty(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    doc = _create_doc(authed_client, db_session, wav_file)
    resp = authed_client.get(f"/documents/{doc['id']}/exports")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_exports_returns_created(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    doc = _create_doc(authed_client, db_session, wav_file)
    r1 = authed_client.post(
        f"/documents/{doc['id']}/export", json={"format": "txt"}
    )
    r2 = authed_client.post(
        f"/documents/{doc['id']}/export", json={"format": "txt"}
    )
    assert r1.status_code == 201
    assert r2.status_code == 201

    resp = authed_client.get(f"/documents/{doc['id']}/exports")
    assert resp.status_code == 200
    exports = resp.json()
    assert len(exports) == 2
    # Both are new files with different IDs
    assert exports[0]["id"] != exports[1]["id"]


# ----------------------------------------------------------------------
# Download
# ----------------------------------------------------------------------

def test_download_returns_file(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    doc = _create_doc(authed_client, db_session, wav_file)
    export = authed_client.post(
        f"/documents/{doc['id']}/export", json={"format": "txt"}
    ).json()

    resp = authed_client.get(export["download_url"])
    assert resp.status_code == 200
    assert "text/plain" in resp.headers["content-type"]
    assert "attachment" in resp.headers["content-disposition"]
    text = resp.content.decode("utf-8")
    assert "export" in text  # title
    assert "Hello." in text or "Speaker 1" in text


def test_download_404_for_foreign_export(
    authed_client: TestClient,
    db_session,
    client: TestClient,
    wav_file: Path,
) -> None:
    doc = _create_doc(authed_client, db_session, wav_file)
    export = authed_client.post(
        f"/documents/{doc['id']}/export", json={"format": "txt"}
    ).json()

    other = client.post(
        "/auth/register",
        json={"email": "dl-foreign@example.com", "password": "password1234"},
    )
    other_token = other.json()["access_token"]

    resp = client.get(
        export["download_url"],
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code == 404
# ----------------------------------------------------------------------
# DOCX export (8B)
# ----------------------------------------------------------------------

def test_export_docx_succeeds(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """Create a DOCX export and verify it's a valid ZIP archive."""
    import zipfile
    from io import BytesIO

    doc = _create_doc(authed_client, db_session, wav_file)
    resp = authed_client.post(
        f"/documents/{doc['id']}/export",
        json={"format": "docx"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["format"] == "docx"
    assert body["file_size_bytes"] > 1000  # DOCX has overhead

    # Download and verify it's a valid DOCX (a ZIP with [Content_Types].xml)
    dl = authed_client.get(body["download_url"])
    assert dl.status_code == 200
    assert (
        "openxmlformats" in dl.headers["content-type"]
        or "docx" in dl.headers["content-type"]
    )

    zip_bytes = BytesIO(dl.content)
    with zipfile.ZipFile(zip_bytes) as zf:
        names = zf.namelist()
        assert "[Content_Types].xml" in names
        assert "word/document.xml" in names


def test_export_docx_contains_text(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """Verify the DOCX contains the transcript text (via XML body)."""
    import zipfile
    from io import BytesIO

    doc = _create_doc(authed_client, db_session, wav_file)
    resp = authed_client.post(
        f"/documents/{doc['id']}/export",
        json={"format": "docx"},
    )
    body = resp.json()
    dl = authed_client.get(body["download_url"])

    with zipfile.ZipFile(BytesIO(dl.content)) as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8")

    # "Hello." and "World." come from our test transcript segments
    assert "Hello" in doc_xml or "World" in doc_xml
    # Speaker labels should be present
    assert "Speaker" in doc_xml

def test_list_exports_mixed_formats(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """Create TXT, DOCX, and PDF exports; list shows all three."""
    doc = _create_doc(authed_client, db_session, wav_file)
    authed_client.post(
        f"/documents/{doc['id']}/export", json={"format": "txt"}
    )
    authed_client.post(
        f"/documents/{doc['id']}/export", json={"format": "docx"}
    )
    authed_client.post(
        f"/documents/{doc['id']}/export", json={"format": "pdf"}
    )

    resp = authed_client.get(f"/documents/{doc['id']}/exports")
    assert resp.status_code == 200
    formats = {e["format"] for e in resp.json()}
    assert formats == {"txt", "docx", "pdf"}
    # ----------------------------------------------------------------------
# PDF export (8C)
# ----------------------------------------------------------------------

def test_export_pdf_succeeds(
    authed_client: TestClient, db_session, wav_file: Path
) -> None:
    """Create a PDF export and verify it's a valid PDF."""
    doc = _create_doc(authed_client, db_session, wav_file)
    resp = authed_client.post(
        f"/documents/{doc['id']}/export",
        json={"format": "pdf"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["format"] == "pdf"
    assert body["file_size_bytes"] > 500  # PDF overhead

    # Download and verify headers
    dl = authed_client.get(body["download_url"])
    assert dl.status_code == 200
    assert "application/pdf" in dl.headers["content-type"]
    assert "attachment" in dl.headers["content-disposition"]

    # PDF magic bytes at offset 0 and standard trailer
    assert dl.content.startswith(b"%PDF-")
    assert b"%%EOF" in dl.content[-1024:]