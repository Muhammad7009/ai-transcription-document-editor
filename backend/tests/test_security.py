"""Password hashing tests."""

from app.core.security import hash_password, verify_password


def test_hash_is_not_plaintext() -> None:
    plain = "correct-horse-battery-staple"
    hashed = hash_password(plain)
    assert hashed != plain
    assert hashed.startswith("$2")


def test_verify_accepts_correct_password() -> None:
    plain = "hunter2-is-a-bad-password"
    hashed = hash_password(plain)
    assert verify_password(plain, hashed) is True


def test_verify_rejects_wrong_password() -> None:
    hashed = hash_password("right-password")
    assert verify_password("wrong-password", hashed) is False


def test_same_password_hashes_differently() -> None:
    plain = "identical-input"
    h1 = hash_password(plain)
    h2 = hash_password(plain)
    assert h1 != h2
    assert verify_password(plain, h1) is True
    assert verify_password(plain, h2) is True