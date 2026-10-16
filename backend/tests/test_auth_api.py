"""
Endpoint-level tests for /auth routes.

Uses FastAPI's TestClient (which wraps httpx) and hits the real DB.
The `clean_db` fixture truncates users and refresh_tokens before and
after each test.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


pytestmark = pytest.mark.usefixtures("clean_db")


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# ----------------------------------------------------------------------
# Register
# ----------------------------------------------------------------------

def test_register_returns_201_and_access_token(client: TestClient) -> None:
    response = client.post(
        "/auth/register",
        json={"email": "new@example.com", "password": "password1234"},
    )
    assert response.status_code == 201

    body = response.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0

    # Refresh cookie set
    assert "refresh_token" in response.cookies


def test_register_rejects_short_password(client: TestClient) -> None:
    response = client.post(
        "/auth/register",
        json={"email": "short@example.com", "password": "1234"},
    )
    assert response.status_code == 422


def test_register_rejects_invalid_email(client: TestClient) -> None:
    response = client.post(
        "/auth/register",
        json={"email": "not-an-email", "password": "password1234"},
    )
    assert response.status_code == 422


def test_register_duplicate_email_returns_409(client: TestClient) -> None:
    client.post(
        "/auth/register",
        json={"email": "dup@example.com", "password": "password1234"},
    )
    response = client.post(
        "/auth/register",
        json={"email": "dup@example.com", "password": "password1234"},
    )
    assert response.status_code == 409


# ----------------------------------------------------------------------
# Login
# ----------------------------------------------------------------------

def test_login_succeeds_with_correct_password(client: TestClient) -> None:
    client.post(
        "/auth/register",
        json={"email": "login@example.com", "password": "password1234"},
    )
    response = client.post(
        "/auth/login",
        json={"email": "login@example.com", "password": "password1234"},
    )
    assert response.status_code == 200
    assert "access_token" in response.json()
    assert "refresh_token" in response.cookies


def test_login_rejects_wrong_password(client: TestClient) -> None:
    client.post(
        "/auth/register",
        json={"email": "wrong@example.com", "password": "password1234"},
    )
    response = client.post(
        "/auth/login",
        json={"email": "wrong@example.com", "password": "nottherightone"},
    )
    assert response.status_code == 401


def test_login_rejects_unknown_email(client: TestClient) -> None:
    response = client.post(
        "/auth/login",
        json={"email": "unknown@example.com", "password": "password1234"},
    )
    assert response.status_code == 401


# ----------------------------------------------------------------------
# Refresh
# ----------------------------------------------------------------------

def test_refresh_rotates_tokens(client: TestClient) -> None:
    client.post(
        "/auth/register",
        json={"email": "rotate@example.com", "password": "password1234"},
    )
    old_cookie = client.cookies.get("refresh_token")
    assert old_cookie is not None

    response = client.post("/auth/refresh")
    assert response.status_code == 200
    assert "access_token" in response.json()

    new_cookie = client.cookies.get("refresh_token")
    assert new_cookie is not None
    assert new_cookie != old_cookie


def test_refresh_rejects_without_cookie(client: TestClient) -> None:
    client.cookies.clear()
    response = client.post("/auth/refresh")
    assert response.status_code == 401


def test_refresh_rejects_invalid_cookie(client: TestClient) -> None:
    client.cookies.clear()
    client.cookies.set("refresh_token", "garbage-value")
    response = client.post("/auth/refresh")
    assert response.status_code == 401


# ----------------------------------------------------------------------
# Logout
# ----------------------------------------------------------------------

def test_logout_revokes_token(client: TestClient) -> None:
    client.post(
        "/auth/register",
        json={"email": "logout@example.com", "password": "password1234"},
    )
    response = client.post("/auth/logout")
    assert response.status_code == 204

    response = client.post("/auth/refresh")
    assert response.status_code == 401


# ----------------------------------------------------------------------
# Me
# ----------------------------------------------------------------------

def test_me_requires_auth(client: TestClient) -> None:
    response = client.get("/auth/me")
    assert response.status_code == 401


def test_me_returns_current_user(client: TestClient) -> None:
    reg = client.post(
        "/auth/register",
        json={"email": "me@example.com", "password": "password1234"},
    )
    token = reg.json()["access_token"]

    response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "me@example.com"
    assert "password_hash" not in body


def test_me_rejects_invalid_token(client: TestClient) -> None:
    response = client.get(
        "/auth/me",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert response.status_code == 401