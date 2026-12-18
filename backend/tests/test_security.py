"""Unit tests for password hashing and JWT tokens."""
import pytest

from app.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip():
    hashed = hash_password("correct horse battery")
    assert hashed != "correct horse battery"
    assert hashed.startswith("$2")
    assert verify_password("correct horse battery", hashed)
    assert not verify_password("wrong password", hashed)


def test_password_hash_uses_random_salt():
    first = hash_password("same password")
    second = hash_password("same password")
    assert first != second
    assert verify_password("same password", first)
    assert verify_password("same password", second)


def test_verify_password_handles_invalid_hash():
    assert not verify_password("anything", "not-a-bcrypt-hash")


def test_password_longer_than_bcrypt_limit_is_rejected():
    with pytest.raises(ValueError):
        hash_password("a" * 73)


def test_access_token_roundtrip():
    token = create_access_token("user-123")
    assert decode_access_token(token) == "user-123"


def test_expired_token_is_rejected():
    token = create_access_token("user-123", minutes=-5)
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_tampered_token_is_rejected():
    token = create_access_token("user-123")
    with pytest.raises(TokenError):
        decode_access_token(token + "tampered")
    with pytest.raises(TokenError):
        decode_access_token("not.a.jwt")
