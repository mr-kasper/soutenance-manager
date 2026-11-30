"""Authentication & registration API tests (BUG-01, BUG-10 as strict xfail)."""

from datetime import timedelta

import pytest
from jose import jwt

from app.core.security import create_access_token
from factories import DEFAULT_PASSWORD, auth, create_user, login

REGISTRATION = {
    "first_name": "Sara",
    "last_name": "Alaoui",
    "cni": "AB123456",
    "cne": "R130000001",
    "email": "sara.alaoui@example.com",
    "phone": "0612345678",
    "password": "Str0ng!Passw0rd",
}


def _register(client, **overrides):
    return client.post("/api/v1/auth/register/student", json={**REGISTRATION, **overrides})


# ----------------------------------------------------------- registration
def test_register_student_creates_inactive_account(client, db):
    from app import models

    response = _register(client)
    assert response.status_code == 201
    assert "pending approval" in response.json()["message"]

    user = db.query(models.User).filter_by(email=REGISTRATION["email"]).one()
    assert user.is_active is False
    assert user.role.value == "student"
    assert user.hashed_password != REGISTRATION["password"]
    assert user.student_details.cne == REGISTRATION["cne"]


@pytest.mark.parametrize(
    "field, overrides",
    [
        ("email", {"cni": "ZZ1", "cne": "ZZ1"}),
        ("CNI", {"email": "other@example.com", "cne": "ZZ2"}),
        ("CNE", {"email": "other2@example.com", "cni": "ZZ3"}),
    ],
)
def test_register_duplicates_return_409(client, field, overrides):
    assert _register(client).status_code == 201
    response = _register(client, **overrides)
    assert response.status_code == 409
    assert field in response.json()["detail"]


def test_register_rejects_invalid_email(client):
    assert _register(client, email="not-an-email").status_code == 422


# ----------------------------------------------------------------- login
def test_login_returns_bearer_token_with_role_claims(client, db):
    user = create_user(db, "professor")
    response = login(client, user.email, DEFAULT_PASSWORD)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    claims = jwt.get_unverified_claims(body["access_token"])
    assert claims["sub"] == user.email
    assert claims["role"] == "professor"
    assert claims["id"] == user.id


def test_login_wrong_password_is_401(client, db):
    user = create_user(db, "student")
    response = login(client, user.email, "wrong-password")
    assert response.status_code == 401
    assert isinstance(response.json()["detail"], str)


def test_login_unknown_account_is_401(client):
    assert login(client, "ghost@example.com", "whatever").status_code == 401


# ------------------------------------------------------------ /users/me
def test_me_requires_a_token(client):
    response = client.get("/api/v1/users/me")
    assert response.status_code == 401


def test_me_returns_profile_without_password(client, db):
    user = create_user(db, "manager")
    response = client.get("/api/v1/users/me", headers=auth(user))
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == user.email and body["role"] == "manager"
    assert "hashed_password" not in body and "password" not in body


@pytest.mark.parametrize("header", ["Bearer garbage", "Bearer a.b.c", "Token abc"])
def test_me_rejects_invalid_tokens(client, header):
    assert client.get("/api/v1/users/me", headers={"Authorization": header}).status_code == 401


def test_me_rejects_expired_token(client, db):
    user = create_user(db, "student")
    token = create_access_token({"sub": user.email, "role": "student", "id": user.id}, expires_delta=timedelta(seconds=-5))
    assert client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_token_of_deleted_user_is_rejected(client, db):
    user = create_user(db, "student")
    headers = auth(user)
    db.delete(user)
    db.commit()
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401


# ------------------------------------------------- BUG-01: pending accounts
@pytest.mark.xfail(strict=True, reason="BUG-01: login does not check is_active (pending accounts get a token)")
def test_pending_student_cannot_log_in(client):
    assert _register(client).status_code == 201
    response = login(client, REGISTRATION["email"], REGISTRATION["password"])
    assert response.status_code in (401, 403)


@pytest.mark.xfail(strict=True, reason="BUG-01: get_current_user does not check is_active")
def test_pending_student_token_is_refused_by_protected_endpoints(client, db):
    pending = create_user(db, "student", is_active=False)
    response = client.get("/api/v1/students/soutenance-requests", headers=auth(pending))
    assert response.status_code in (401, 403)


def test_approved_student_can_log_in(client, db):
    from app import models

    assert _register(client).status_code == 201
    user = db.query(models.User).filter_by(email=REGISTRATION["email"]).one()
    user.is_active = True
    db.commit()
    assert login(client, REGISTRATION["email"], REGISTRATION["password"]).status_code == 200


# ---------------------------------------------- BUG-10: login hardening
@pytest.mark.xfail(strict=True, reason="BUG-10: login reveals whether an account exists")
def test_login_does_not_reveal_account_existence(client, db):
    user = create_user(db, "student")
    unknown = login(client, "ghost@example.com", "whatever").json()["detail"]
    wrong_password = login(client, user.email, "whatever").json()["detail"]
    assert unknown == wrong_password


@pytest.mark.xfail(strict=True, reason="BUG-10: no rate limiting on /auth/login")
def test_login_is_rate_limited_after_repeated_failures(client, db):
    user = create_user(db, "student")
    codes = [login(client, user.email, f"wrong-{i}").status_code for i in range(15)]
    assert 429 in codes


@pytest.mark.xfail(strict=True, reason="BUG-10: no password policy at registration")
def test_registration_rejects_weak_password(client):
    response = _register(client, password="1")
    assert response.status_code in (400, 422)
