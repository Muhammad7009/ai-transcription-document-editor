"""
Health endpoint tests.

These tests exercise the HTTP layer only. They do NOT require a
running MySQL instance — the `/health` endpoint is designed to
report database unavailability without failing.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_200() -> None:
    """The endpoint must always return 200, even if the DB is down."""
    response = client.get("/health")
    assert response.status_code == 200


def test_health_shape() -> None:
    """The response body must include the documented keys."""
    response = client.get("/health")
    body = response.json()

    assert "status" in body
    assert "database" in body
    assert body["status"] == "ok"
    assert body["database"] in {"ok", "unavailable"}


def test_root_endpoint() -> None:
    """The root endpoint identifies the service."""
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "ai-transcription-document-editor"