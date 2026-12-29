"""Phase 2 tests: registration, JWT rotation, password recovery, Super Admin, and workspace isolation."""

from datetime import timedelta
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.bootstrap import bootstrap_super_admin
from app.core.config import get_settings
from app.models.collections import (
    PASSWORD_RESETS_COLLECTION,
    USERS_COLLECTION,
    WORKSPACES_COLLECTION,
)
from app.repositories.base import WorkspaceScopedRepository
from app.repositories.workspace_repository import WorkspaceRepository
from app.services.email_delivery import get_dev_delivery_outbox
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"
ALT_PW = "NewSecure#2026"


def _register_user(
    client: TestClient,
    *,
    full_name: str,
    email: str,
    password: str = STRONG_PW,
    company_name: str | None = None,
    extra: dict | None = None,
):
    body = {
        "full_name": full_name,
        "email": email,
        "password": password,
        "confirm_password": password,
    }
    if company_name is not None:
        body["company_name"] = company_name
    if extra:
        body.update(extra)
    return client.post("/api/v1/auth/register", json=body)


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _extract_token(link: str) -> str:
    return parse_qs(urlparse(link).query)["token"][0]


# ---------------------------------------------------------------------------
# 1. Registration & Workspace Creation
# ---------------------------------------------------------------------------


def test_user_registration_creates_independent_workspace(client: TestClient, mock_db):
    res = _register_user(
        client,
        full_name="Alice Professional",
        email=" Alice@Example.com ",
        company_name="Alice Studio",
        extra={"account_type": "super_admin", "workspace_id": "forged-ws"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["access_token"]
    assert data["user"]["email"] == "alice@example.com"
    assert data["user"]["account_type"] == "user"
    assert data["user"]["status"] == "active"
    assert data["user"]["approval_status"] == "pending"
    assert data["user"]["workspace_id"] != "forged-ws"
    assert data["workspace"]["id"] == data["user"]["workspace_id"]
    assert data["workspace"]["owner_user_id"] == data["user"]["id"]
    assert "password_hash" not in res.text

    stored = mock_db[USERS_COLLECTION].find_one({"_id": data["user"]["id"]})
    assert stored["password_hash"].startswith("$argon2id$")

    settings = get_settings()
    assert settings.cookie_name in res.cookies


def test_registration_duplicate_invalid_weak_and_rollback(client: TestClient, mock_db):
    first = _register_user(client, full_name="Alice", email="alice@example.com")
    assert first.status_code == 201

    dup = _register_user(client, full_name="Alice 2", email="ALICE@example.com")
    assert dup.status_code == 409

    bad_email = _register_user(client, full_name="Bad", email="not-an-email")
    assert bad_email.status_code == 422

    weak_pw = _register_user(
        client, full_name="Weak", email="weak@example.com", password="weak"
    )
    assert weak_pw.status_code == 422

    with patch(
        "app.repositories.user_repository.UserRepository.create",
        side_effect=RuntimeError("Simulated insert error"),
    ):
        fail = _register_user(
            client, full_name="Rollback", email="rollback@example.com"
        )
    assert fail.status_code == 500
    assert mock_db[WORKSPACES_COLLECTION].count_documents({}) == 1
    assert mock_db[USERS_COLLECTION].count_documents({}) == 1


# ---------------------------------------------------------------------------
# 2. Authentication, Refresh Rotation, Logout & Brute-Force Protection
# ---------------------------------------------------------------------------


def test_login_errors_and_rate_limit(client: TestClient):
    _register_user(client, full_name="Alice", email="alice@example.com")

    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword#1"},
    )
    assert bad_pw.status_code == 401

    for _ in range(4):
        client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "WrongPassword#1"},
        )
    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": STRONG_PW},
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_expired_access_token_rejected(client: TestClient):
    reg = _register_user(client, full_name="Alice", email="alice@example.com").json()
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": reg["user"]["id"],
            "workspace_id": reg["workspace"]["id"],
            "account_type": "user",
            "sid": "any",
            "type": "access",
            "exp": int((utc_now() - timedelta(minutes=5)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get("/api/v1/auth/me", headers=_auth_header(expired)).status_code == 401


def test_refresh_rotation_reuse_detection_and_logout(client: TestClient):
    _register_user(client, full_name="Alice", email="alice@example.com")
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": STRONG_PW, "remember_me": True},
    )
    assert login_res.status_code == 200
    settings = get_settings()
    cookie_1 = login_res.cookies[settings.cookie_name]

    client.cookies.set(settings.cookie_name, cookie_1)
    rot_res = client.post("/api/v1/auth/refresh")
    assert rot_res.status_code == 200
    cookie_2 = rot_res.cookies[settings.cookie_name]
    access_2 = rot_res.json()["access_token"]
    assert cookie_2 != cookie_1

    # Reusing revoked refresh cookie revokes all sessions for the user and clears cookie.
    client.cookies.set(settings.cookie_name, cookie_1)
    reuse_res = client.post("/api/v1/auth/refresh")
    assert reuse_res.status_code == 401
    assert "Max-Age=0" in (reuse_res.headers.get("set-cookie") or "")

    client.cookies.set(settings.cookie_name, cookie_2)
    assert client.post("/api/v1/auth/refresh").status_code == 401

    # Fresh login -> logout revokes session cleanly.
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": STRONG_PW},
    )
    access_3 = relogin.json()["access_token"]
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401
    assert client.get("/api/v1/auth/me", headers=_auth_header(access_3)).status_code == 401
    assert client.get("/api/v1/auth/me", headers=_auth_header(access_2)).status_code == 401


# ---------------------------------------------------------------------------
# 3. Profile Management & Password Recovery
# ---------------------------------------------------------------------------


def test_user_profile_updates_and_immutability(client: TestClient, mock_db):
    reg = _register_user(client, full_name="Alice", email="alice@example.com").json()
    mock_db[USERS_COLLECTION].update_one(
        {"_id": reg["user"]["id"]},
        {"$set": {"approval_status": "approved"}},
    )
    token = reg["access_token"]

    me = client.get("/api/v1/users/me", headers=_auth_header(token))
    assert me.status_code == 200
    assert me.json()["id"] == reg["user"]["id"]

    # Attempting to escalate account_type or change workspace_id/status must be ignored.
    patch_res = client.patch(
        "/api/v1/users/me",
        headers=_auth_header(token),
        json={
            "full_name": "Alice Updated",
            "company_name": "Acme Labs",
            "account_type": "super_admin",
            "workspace_id": "other-workspace",
            "status": "suspended",
        },
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["full_name"] == "Alice Updated"
    assert updated["company_name"] == "Acme Labs"
    assert updated["account_type"] == "user"
    assert updated["workspace_id"] == reg["workspace"]["id"]
    assert updated["status"] == "active"

    # Change password securely.
    bad_cp = client.post(
        "/api/v1/users/me/change-password",
        headers=_auth_header(token),
        json={
            "current_password": "WrongPassword#1",
            "new_password": ALT_PW,
            "confirm_password": ALT_PW,
        },
    )
    assert bad_cp.status_code == 400

    good_cp = client.post(
        "/api/v1/users/me/change-password",
        headers=_auth_header(token),
        json={
            "current_password": STRONG_PW,
            "new_password": ALT_PW,
            "confirm_password": ALT_PW,
        },
    )
    assert good_cp.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": ALT_PW},
        ).status_code
        == 200
    )


def test_forgot_and_reset_password_security(client: TestClient, mock_db):
    _register_user(client, full_name="Alice", email="alice@example.com")

    res_known = client.post(
        "/api/v1/auth/forgot-password", json={"email": "alice@example.com"}
    )
    res_unknown = client.post(
        "/api/v1/auth/forgot-password", json={"email": "missing@example.com"}
    )
    assert res_known.status_code == 200
    assert res_unknown.status_code == 200
    assert res_known.json() == res_unknown.json()

    reset_link = get_dev_delivery_outbox().last_dispatched["reset:alice@example.com"]
    reset_token = _extract_token(reset_link)

    stored_reset = mock_db[PASSWORD_RESETS_COLLECTION].find_one({})
    assert stored_reset["token_hash"] != reset_token

    # Invalid token rejected.
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={
                "token": "invalid-reset-token-123456",
                "new_password": ALT_PW,
                "confirm_password": ALT_PW,
            },
        ).status_code
        == 400
    )

    # Valid reset succeeds and revokes existing refresh sessions.
    reset_ok = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": ALT_PW,
            "confirm_password": ALT_PW,
        },
    )
    assert reset_ok.status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401

    # Reused reset token rejected.
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={
                "token": reset_token,
                "new_password": ALT_PW,
                "confirm_password": ALT_PW,
            },
        ).status_code
        == 400
    )

    # Expired reset token rejected.
    client.post("/api/v1/auth/forgot-password", json={"email": "alice@example.com"})
    expired_token = _extract_token(
        get_dev_delivery_outbox().last_dispatched["reset:alice@example.com"]
    )
    mock_db[PASSWORD_RESETS_COLLECTION].update_many(
        {"used_at": None},
        {"$set": {"expires_at": utc_now() - timedelta(minutes=1)}},
    )
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={
                "token": expired_token,
                "new_password": STRONG_PW,
                "confirm_password": STRONG_PW,
            },
        ).status_code
        == 400
    )


# ---------------------------------------------------------------------------
# 4. Platform Super Admin & Cross-User Workspace Isolation
# ---------------------------------------------------------------------------


def test_super_admin_bootstrap_access_and_account_suspension(client: TestClient, mock_db):
    # Controlled bootstrap creates exactly one global Super Admin.
    assert bootstrap_super_admin(mock_db) is True
    assert bootstrap_super_admin(mock_db) is False
    assert mock_db[USERS_COLLECTION].count_documents({"account_type": "super_admin"}) == 1

    user_a = _register_user(client, full_name="User A", email="usera@example.com").json()
    mock_db[USERS_COLLECTION].update_one(
        {"_id": user_a["user"]["id"]},
        {"$set": {"approval_status": "approved"}},
    )
    user_a_token = user_a["access_token"]
    user_a_id = user_a["user"]["id"]

    # Normal user is blocked from all Super Admin endpoints.
    assert client.get("/api/v1/admin/users", headers=_auth_header(user_a_token)).status_code == 403
    assert (
        client.get(f"/api/v1/admin/users/{user_a_id}", headers=_auth_header(user_a_token)).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/admin/users/{user_a_id}/status",
            headers=_auth_header(user_a_token),
            json={"status": "suspended"},
        ).status_code
        == 403
    )

    # Super Admin logs in.
    settings = get_settings()
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": settings.super_admin_email, "password": settings.super_admin_password},
    )
    assert admin_login.status_code == 200
    admin_data = admin_login.json()
    admin_token = admin_data["access_token"]
    assert admin_data["user"]["account_type"] == "super_admin"

    # Admin lists users safely (no password hashes or refresh tokens).
    listed = client.get("/api/v1/admin/users", headers=_auth_header(admin_token))
    assert listed.status_code == 200
    assert "password_hash" not in listed.text
    assert len(listed.json()) == 2

    # Admin cannot deactivate the Super Admin account itself.
    assert (
        client.patch(
            f"/api/v1/admin/users/{admin_data['user']['id']}/status",
            headers=_auth_header(admin_token),
            json={"status": "suspended"},
        ).status_code
        == 400
    )

    # Admin suspends User A -> User A immediately loses access.
    suspend_res = client.patch(
        f"/api/v1/admin/users/{user_a_id}/status",
        headers=_auth_header(admin_token),
        json={"status": "suspended"},
    )
    assert suspend_res.status_code == 200
    assert suspend_res.json()["status"] == "suspended"

    assert client.get("/api/v1/users/me", headers=_auth_header(user_a_token)).status_code == 403
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "usera@example.com", "password": STRONG_PW},
        ).status_code
        == 403
    )

    # Admin reactivates User A -> User A can sign in again.
    reactivate = client.patch(
        f"/api/v1/admin/users/{user_a_id}/status",
        headers=_auth_header(admin_token),
        json={"status": "active"},
    )
    assert reactivate.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "usera@example.com", "password": STRONG_PW},
        ).status_code
        == 200
    )


def test_cross_user_workspace_isolation(client: TestClient, mock_db):
    user_a = _register_user(client, full_name="User A", email="usera@example.com").json()
    user_b = _register_user(client, full_name="User B", email="userb@example.com").json()

    ws_a = user_a["workspace"]["id"]
    ws_b = user_b["workspace"]["id"]
    assert ws_a != ws_b

    # Workspace ownership repository prevents cross-user workspace lookup.
    ws_repo = WorkspaceRepository(mock_db)
    assert ws_repo.find_by_id_owned(ws_b, user_a["user"]["id"]) is None
    assert ws_repo.find_by_id_owned(ws_a, user_a["user"]["id"]) is not None

    # WorkspaceScopedRepository enforces strict workspace_id filtering for future modules.
    class SampleResourceRepo(WorkspaceScopedRepository):
        collection_name = "sample_workspace_docs"

    repo = SampleResourceRepo(mock_db)
    repo.collection.insert_one({"_id": "doc-b", "workspace_id": ws_b, "title": "Secret B"})
    assert repo.find_one_in_workspace(ws_a, {"_id": "doc-b"}) is None
    assert repo.find_one_in_workspace(ws_b, {"_id": "doc-b"}) is not None
    with pytest.raises(ValueError):
        repo.find_one_in_workspace("", {"_id": "doc-b"})

    # Forged JWT with User A's user_id but User B's workspace_id is rejected.
    mock_db[USERS_COLLECTION].update_one(
        {"_id": user_a["user"]["id"]},
        {"$set": {"approval_status": "approved"}},
    )
    settings = get_settings()
    forged_jwt = jwt.encode(
        {
            "sub": user_a["user"]["id"],
            "workspace_id": ws_b,
            "account_type": "user",
            "sid": "any",
            "type": "access",
            "exp": int((utc_now() + timedelta(minutes=10)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get("/api/v1/users/me", headers=_auth_header(forged_jwt)).status_code == 401


def test_pymongo_failure_returns_503_without_stack_trace(client: TestClient):
    from pymongo.errors import ServerSelectionTimeoutError

    with patch(
        "app.repositories.user_repository.UserRepository.find_by_email",
        side_effect=ServerSelectionTimeoutError("connection refused"),
    ):
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": STRONG_PW},
        )
    assert res.status_code == 503
    assert res.json() == {"detail": "Database service is temporarily unavailable."}

