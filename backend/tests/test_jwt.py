"""JWT and refresh-token utility tests."""

import uuid

import pytest

from app.core.jwt import (
    TokenError,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
)
from app.core.token_hash import hash_refresh_token


def test_access_token_round_trip() -> None:
    user_id = uuid.uuid4()
    token = create_access_token(user_id)
    decoded = decode_access_token(token)
    assert decoded == user_id


def test_access_token_rejects_garbage() -> None:
    with pytest.raises(TokenError):
        decode_access_token("not-a-jwt")


def test_access_token_rejects_tampered_signature() -> None:
    user_id = uuid.uuid4()
    token = create_access_token(user_id)
    tampered = token[:-4] + "AAAA"
    with pytest.raises(TokenError):
        decode_access_token(tampered)


def test_refresh_token_is_opaque() -> None:
    token = generate_refresh_token()
    assert isinstance(token, str)
    assert len(token) >= 60


def test_refresh_tokens_are_unique() -> None:
    tokens = {generate_refresh_token() for _ in range(100)}
    assert len(tokens) == 100


def test_refresh_token_hash_is_deterministic() -> None:
    token = "some-opaque-token-value"
    assert hash_refresh_token(token) == hash_refresh_token(token)


def test_refresh_token_hash_length() -> None:
    token = generate_refresh_token()
    assert len(hash_refresh_token(token)) == 64