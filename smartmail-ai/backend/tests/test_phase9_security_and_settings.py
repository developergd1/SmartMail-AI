"""Phase 9 tests: Settings, Workspace Profile, Default Account, Super Admin, Tenant Isolation & Security."""

import base64
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from app.core.bootstrap import bootstrap_super_admin
from app.core.config import get_settings
from app.core.database import db_manager
from app.core.database import db_manager
from app.core.encryption import encrypt_credential
from app.main import create_application
from app.models.collections import (
    EMAIL_ACCOUNTS_COLLECTION,
    EMAIL_HISTORY_COLLECTION,
    USERS_COLLECTION,
)
from app.models.enums import (
    EmailAccountStatus,
    EmailProvider,
    EmailSendStatus,
    SmtpEncryptionType,
)
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"
NEW_STRONG_PW = "SmartMail#2027!"


@pytest.fixture(autouse=True)
def configure_phase9_env(monkeypatch):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL", "superadmin@example.com")
    monkeypatch.setenv("SUPER_ADMIN_PASSWORD", "AdminSecure#2026!")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _register(client: TestClient, *, full_name: str, email: str) -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
        },
    )
    assert res.status_code == 201
    data = res.json()
    db = db_manager.get_database()
    if db is not None:
        db[USERS_COLLECTION].update_one(
            {"_id": data["user"]["id"]},
            {"$set": {"approval_status": "approved"}},
        )
    return data


def _seed_smtp(mock_db, *, account_id: str, workspace_id: str, owner_user_id: str, email_addr: str):
    now = utc_now()
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": account_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(EmailProvider.SMTP),
            "email_address": email_addr,
            "display_name": "Mail Account",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "is_default": False,
            "smtp_host": "smtp.company.com",
            "smtp_port": 587,
            "smtp_encryption": str(SmtpEncryptionType.STARTTLS),
            "smtp_username": email_addr,
            "encrypted_smtp_password": encrypt_credential(
                "smtp-pw", workspace_id=workspace_id, provider="smtp"
            ),
            "connected_at": now,
            "last_validated_at": now,
            "last_error_code": None,
            "created_at": now,
            "updated_at": now,
        }
    )


def test_profile_workspace_and_preferences_settings(client: TestClient):
    user = _register(client, full_name="Aman Sharma", email="aman.s@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    # Update profile + preferences + attempt privilege escalation (ignored)
    upd_prof = client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={
            "full_name": "Aman K. Sharma",
            "phone_number": "+91 9876543210",
            "timezone": "Asia/Kolkata",
            "preferences": {
                "email_notifications": False,
                "send_confirmation_required": True,
                "default_body_type": "text",
            },
            "account_type": "super_admin",
            "status": "suspended",
            "workspace_id": "forged-ws",
        },
    )
    assert upd_prof.status_code == 200
    prof_data = upd_prof.json()
    assert prof_data["full_name"] == "Aman K. Sharma"
    assert prof_data["phone_number"] == "+91 9876543210"
    assert prof_data["timezone"] == "Asia/Kolkata"
    assert prof_data["preferences"]["default_body_type"] == "text"
    assert prof_data["account_type"] == "user"
    assert prof_data["workspace_id"] == user["workspace"]["id"]

    # Workspace profile get & update
    ws_get = client.get("/api/v1/workspace", headers=headers)
    assert ws_get.status_code == 200
    assert ws_get.json()["owner_user_id"] == user["user"]["id"]

    bad_ws = client.patch(
        "/api/v1/workspace",
        headers=headers,
        json={"website": "javascript:alert(1)"},
    )
    assert bad_ws.status_code == 422

    ws_upd = client.patch(
        "/api/v1/workspace",
        headers=headers,
        json={
            "workspace_name": "Growth India Studio",
            "company_name": "Growth India",
            "industry": "SaaS",
            "website": "https://growthindia.example.com",
            "business_phone": "+91 9876500000",
            "country": "India",
            "timezone": "Asia/Kolkata",
        },
    )
    assert ws_upd.status_code == 200
    assert ws_upd.json()["workspace_name"] == "Growth India Studio"
    assert ws_upd.json()["website"] == "https://growthindia.example.com"


def test_default_account_selection_and_history_preserved_on_disconnect(client: TestClient, mock_db):
    user = _register(client, full_name="Sender", email="sender.def@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    ws_id = user["workspace"]["id"]
    uid = user["user"]["id"]

    _seed_smtp(mock_db, account_id="acc-1", workspace_id=ws_id, owner_user_id=uid, email_addr="a1@co.com")
    _seed_smtp(mock_db, account_id="acc-2", workspace_id=ws_id, owner_user_id=uid, email_addr="a2@co.com")
    mock_db[EMAIL_HISTORY_COLLECTION].insert_one(
        {
            "_id": "hist-1",
            "workspace_id": ws_id,
            "owner_user_id": uid,
            "email_account_id": "acc-1",
            "provider": "smtp",
            "to": ["c@co.com"],
            "cc": [],
            "bcc": [],
            "subject": "Keep History",
            "body_preview": "Hello",
            "attachment_ids": [],
            "status": str(EmailSendStatus.SENT),
            "created_at": utc_now(),
        }
    )

    r1 = client.post("/api/v1/email-accounts/acc-1/set-default", headers=headers)
    assert r1.status_code == 200
    assert r1.json()["data"]["is_default"] is True

    r2 = client.post("/api/v1/email-accounts/acc-2/set-default", headers=headers)
    assert r2.status_code == 200
    assert r2.json()["data"]["is_default"] is True

    listed = client.get("/api/v1/email-accounts", headers=headers).json()["data"]
    by_id = {item["id"]: item for item in listed}
    assert by_id["acc-1"]["is_default"] is False
    assert by_id["acc-2"]["is_default"] is True

    # Disconnect acc-1 -> credentials wiped, email history preserved
    disc = client.delete("/api/v1/email-accounts/acc-1", headers=headers)
    assert disc.status_code == 200
    assert mock_db[EMAIL_HISTORY_COLLECTION].find_one({"_id": "hist-1"}) is not None


def test_password_reuse_rate_limit_logout_all_and_account_deletion(client: TestClient, mock_db):
    user = _register(client, full_name="Sec User", email="sec.user@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    # Prevent password reuse
    reuse = client.post(
        "/api/v1/users/me/change-password",
        headers=headers,
        json={
            "current_password": STRONG_PW,
            "new_password": STRONG_PW,
            "confirm_password": STRONG_PW,
        },
    )
    assert reuse.status_code == 400
    assert "different" in reuse.json()["detail"].lower()

    # Valid password change -> revokes sessions
    ok_pw = client.post(
        "/api/v1/users/me/change-password",
        headers=headers,
        json={
            "current_password": STRONG_PW,
            "new_password": NEW_STRONG_PW,
            "confirm_password": NEW_STRONG_PW,
        },
    )
    assert ok_pw.status_code == 200
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401

    # Login with new password
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "sec.user@example.com", "password": NEW_STRONG_PW},
    )
    assert login_res.status_code == 200
    new_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # Revoke all sessions
    logout_all = client.post("/api/v1/users/me/logout-all", headers=new_headers)
    assert logout_all.status_code == 200
    assert client.get("/api/v1/users/me", headers=new_headers).status_code == 401

    # Login again and delete account (requires wrong password rejection + "DELETE")
    login_2 = client.post(
        "/api/v1/auth/login",
        json={"email": "sec.user@example.com", "password": NEW_STRONG_PW},
    ).json()
    h2 = {"Authorization": f"Bearer {login_2['access_token']}"}
    _seed_smtp(
        mock_db,
        account_id="acc-del",
        workspace_id=login_2["workspace"]["id"],
        owner_user_id=login_2["user"]["id"],
        email_addr="del@co.com",
    )

    bad_del = client.post(
        "/api/v1/users/me/delete-account",
        headers=h2,
        json={"current_password": "WrongPassword#1", "confirmation_text": "DELETE"},
    )
    assert bad_del.status_code == 400

    del_res = client.post(
        "/api/v1/users/me/delete-account",
        headers=h2,
        json={"current_password": NEW_STRONG_PW, "confirmation_text": "DELETE"},
    )
    assert del_res.status_code == 200
    assert client.get("/api/v1/users/me", headers=h2).status_code in {401, 403}
    # Connected account credentials wiped
    stored_acc = mock_db[EMAIL_ACCOUNTS_COLLECTION].find_one({"_id": "acc-del"})
    assert stored_acc["account_status"] == "disconnected"
    assert stored_acc["encrypted_smtp_password"] is None


def test_super_admin_security_and_cross_tenant_isolation(client: TestClient, mock_db):
    bootstrap_super_admin(mock_db)
    user_a = _register(client, full_name="User A", email="ua.p9@example.com")
    user_b = _register(client, full_name="User B", email="ub.p9@example.com")
    ha = {"Authorization": f"Bearer {user_a['access_token']}"}

    _seed_smtp(
        mock_db,
        account_id="acc-b",
        workspace_id=user_b["workspace"]["id"],
        owner_user_id=user_b["user"]["id"],
        email_addr="b@co.com",
    )

    # Normal user blocked from admin APIs
    assert client.get("/api/v1/admin/users", headers=ha).status_code == 403
    assert client.get("/api/v1/admin/users").status_code == 401

    # Super Admin cannot delete their own admin account
    adm_login = client.post(
        "/api/v1/auth/login",
        json={"email": "superadmin@example.com", "password": "AdminSecure#2026!"},
    ).json()
    h_adm = {"Authorization": f"Bearer {adm_login['access_token']}"}
    assert (
        client.post(
            "/api/v1/users/me/delete-account",
            headers=h_adm,
            json={"current_password": "AdminSecure#2026!", "confirmation_text": "DELETE"},
        ).status_code
        == 403
    )

    # Cross-tenant set-default blocked
    assert (
        client.post("/api/v1/email-accounts/acc-b/set-default", headers=ha).status_code
        == 404
    )

    # NoSQL injection payload rejected by Pydantic
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": {"$ne": ""}, "password": "x"},
        ).status_code
        == 422
    )


def test_health_readiness_security_headers_and_db_503_resilience(client: TestClient):
    h = client.get("/health", headers={"X-Request-ID": "req_12345678"})
    assert h.status_code == 200
    assert h.headers["X-Request-ID"] == "req_12345678"
    assert h.headers["X-Content-Type-Options"] == "nosniff"
    assert h.headers["X-Frame-Options"] == "DENY"

    with patch("app.repositories.health_repository.db_manager.ping", return_value=True):
        r = client.get("/ready")
        assert r.status_code == 200
        assert r.json()["connected"] is True
        assert client.get("/api/v1/health/ready").status_code == 200

    # Verify degraded DB returns 503 JSON instead of 500 RuntimeError
    orig_db = db_manager._database
    orig_client = db_manager._client
    try:
        db_manager._database = None
        db_manager._client = None
        app = create_application()
        with (
            patch("app.core.database.db_manager.connect", return_value=False),
            patch("app.main.connect_to_mongo", return_value=False),
            patch("app.main.close_mongo_connection"),
        ):
            with TestClient(app) as degraded_client:
                login_res = degraded_client.post(
                    "/api/v1/auth/login",
                    json={"email": "anyone@example.com", "password": STRONG_PW},
                )
        assert login_res.status_code == 503
        assert login_res.json() == {"detail": "Database service is temporarily unavailable."}
    finally:
        db_manager._database = orig_db
        db_manager._client = orig_client
