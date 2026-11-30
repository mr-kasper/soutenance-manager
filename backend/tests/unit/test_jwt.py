"""Unit tests for app.core.security (JWT + password hashing)."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from jose import jwt

from app.core import security
from app.core.config import settings


@pytest.fixture(autouse=True)
def _fast_hash(app_module):
    # app_module lowers bcrypt rounds once per session
    return app_module


def test_token_round_trip_keeps_claims():
    token = security.create_access_token({"sub": "a@example.com", "role": "student", "id": 7})
    payload = security.verify_token(token)
    assert payload["sub"] == "a@example.com"
    assert payload["role"] == "student"
    assert payload["id"] == 7
    assert payload["exp"] > payload["iat"]


def test_default_expiry_uses_settings():
    token = security.create_access_token({"sub": "a@example.com"})
    payload = jwt.get_unverified_claims(token)
    assert payload["exp"] - payload["iat"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60


def test_custom_expiry_is_honoured():
    token = security.create_access_token({"sub": "a@example.com"}, expires_delta=timedelta(minutes=5))
    payload = jwt.get_unverified_claims(token)
    assert payload["exp"] - payload["iat"] == 300


def test_expired_token_is_rejected_with_401():
    token = security.create_access_token({"sub": "a@example.com"}, expires_delta=timedelta(seconds=-10))
    with pytest.raises(HTTPException) as err:
        security.verify_token(token)
    assert err.value.status_code == 401
    assert err.value.headers == {"WWW-Authenticate": "Bearer"}


def test_token_signed_with_another_key_is_rejected():
    forged = jwt.encode(
        {"sub": "manager@example.com", "role": "manager", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        "not-the-server-secret",
        algorithm="HS256",
    )
    with pytest.raises(HTTPException) as err:
        security.verify_token(forged)
    assert err.value.status_code == 401


def test_tampered_payload_is_rejected():
    token = security.create_access_token({"sub": "s@example.com", "role": "student"})
    header, payload, signature = token.split(".")
    forged_payload = jwt.encode({"sub": "s@example.com", "role": "manager"}, "x", algorithm="HS256").split(".")[1]
    with pytest.raises(HTTPException):
        security.verify_token(".".join([header, forged_payload, signature]))


def test_alg_none_token_is_rejected():
    unsigned = jwt.encode({"sub": "manager@example.com", "role": "manager"}, "x", algorithm="HS256")
    header_none = "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0"  # {"alg":"none","typ":"JWT"}
    token = ".".join([header_none, unsigned.split(".")[1], ""])
    with pytest.raises(HTTPException):
        security.verify_token(token)


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c", "Bearer x.y.z"])
def test_garbage_tokens_are_rejected(garbage):
    with pytest.raises(HTTPException):
        security.verify_token(garbage)


def test_password_hash_is_salted_and_verifiable():
    first = security.get_password_hash("S3cret!pass")
    second = security.get_password_hash("S3cret!pass")
    assert first != second
    assert first.startswith("$2")
    assert security.verify_password("S3cret!pass", first)
    assert not security.verify_password("wrong", first)
