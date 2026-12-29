"""Phase 3 tests: dashboard APIs, data availability, error handling, and workspace isolation."""

from datetime import timedelta
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from app.core.bootstrap import bootstrap_super_admin
from app.core.config import get_settings
from app.core.database import db_manager
from app.models.collections import (
    ACTIVITY_LOGS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
    USERS_COLLECTION,
)
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"


def _register_user(client: TestClient, *, full_name: str, email: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
        },
    )
    if res.status_code == 201:
        db = db_manager.get_database()
        if db is not None:
            db[USERS_COLLECTION].update_one(
                {"_id": res.json()["user"]["id"]},
                {"$set": {"approval_status": "approved"}},
            )
    return res


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_dashboard_endpoints_require_authentication(client: TestClient):
    assert client.get("/api/v1/dashboard/overview").status_code == 401
    assert client.get("/api/v1/dashboard/connected-accounts").status_code == 401
    assert client.get("/api/v1/dashboard/recent-activity").status_code == 401


def test_dashboard_empty_database_and_unavailable_statistics(client: TestClient):
    reg = _register_user(client, full_name="Alice User", email="alice@example.com").json()
    token = reg["access_token"]
    ws_id = reg["workspace"]["id"]

    overview = client.get("/api/v1/dashboard/overview", headers=_auth_header(token))
    assert overview.status_code == 200
    body = overview.json()
    assert body["success"] is True
    assert body["data"]["workspace_id"] == ws_id

    stats = body["data"]["statistics"]
    assert stats["total_emails_sent"] == {"value": None, "available": False}
    assert stats["total_emails_received"] == {"value": None, "available": False}
    assert stats["total_drafts"] == {"value": None, "available": False}
    assert stats["connected_accounts"] == {"value": 0, "available": True}

    accounts = client.get(
        "/api/v1/dashboard/connected-accounts", headers=_auth_header(token)
    )
    assert accounts.status_code == 200
    assert accounts.json() == {"success": True, "data": []}

    activity = client.get(
        "/api/v1/dashboard/recent-activity", headers=_auth_header(token)
    )
    assert activity.status_code == 200
    assert activity.json() == {
        "success": True,
        "data": {"items": [], "total": 0, "limit": 10, "offset": 0},
    }


def test_dashboard_rejects_expired_jwt_and_suspended_user(client: TestClient, mock_db):
    bootstrap_super_admin(mock_db)
    reg = _register_user(client, full_name="Alice User", email="alice@example.com").json()
    token = reg["access_token"]
    user_id = reg["user"]["id"]
    ws_id = reg["workspace"]["id"]

    settings = get_settings()
    expired_jwt = jwt.encode(
        {
            "sub": user_id,
            "workspace_id": ws_id,
            "account_type": "user",
            "sid": "any",
            "type": "access",
            "exp": int((utc_now() - timedelta(minutes=5)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert (
        client.get("/api/v1/dashboard/overview", headers=_auth_header(expired_jwt)).status_code
        == 401
    )

    # Super Admin suspends Alice -> dashboard access is blocked with 403.
    adm_token = client.post(
        "/api/v1/auth/login",
        json={"email": settings.super_admin_email, "password": settings.super_admin_password},
    ).json()["access_token"]
    assert (
        client.patch(
            f"/api/v1/admin/users/{user_id}/status",
            headers=_auth_header(adm_token),
            json={"status": "suspended"},
        ).status_code
        == 200
    )

    for path in (
        "/api/v1/dashboard/overview",
        "/api/v1/dashboard/connected-accounts",
        "/api/v1/dashboard/recent-activity",
    ):
        assert client.get(path, headers=_auth_header(token)).status_code == 403


def test_dashboard_handles_database_failure_gracefully(client: TestClient):
    reg = _register_user(client, full_name="Alice User", email="alice@example.com").json()
    token = reg["access_token"]

    with patch(
        "app.repositories.dashboard_repository.DashboardRepository.count_connected_accounts",
        side_effect=ServerSelectionTimeoutError("db unreachable"),
    ):
        res = client.get("/api/v1/dashboard/overview", headers=_auth_header(token))
    assert res.status_code == 503
    assert res.json() == {"detail": "Database service is temporarily unavailable."}


def test_dashboard_workspace_isolation_and_no_secret_exposure(client: TestClient, mock_db):
    user_a = _register_user(client, full_name="User A", email="usera@example.com").json()
    user_b = _register_user(client, full_name="User B", email="userb@example.com").json()

    ws_a = user_a["workspace"]["id"]
    ws_b = user_b["workspace"]["id"]
    token_a = user_a["access_token"]
    token_b = user_b["access_token"]
    now = utc_now()

    # Seed workspace-isolated connected accounts (including secret fields that must never be returned).
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_many(
        [
            {
                "_id": "acc-a1",
                "workspace_id": ws_a,
                "provider": "gmail",
                "email_address": "a1@gmail.com",
                "display_name": "Alice Gmail",
                "connection_status": "connected",
                "oauth_access_token": "secret-token-a",
                "created_at": now,
            },
            {
                "_id": "acc-b1",
                "workspace_id": ws_b,
                "provider": "outlook",
                "email_address": "b1@outlook.com",
                "display_name": "Bob Outlook",
                "connection_status": "connected",
                "oauth_refresh_token": "secret-token-b1",
                "created_at": now,
            },
            {
                "_id": "acc-b2",
                "workspace_id": ws_b,
                "provider": "smtp",
                "email_address": "b2@custom.com",
                "display_name": "Bob SMTP",
                "connection_status": "connected",
                "smtp_password": "secret-password-b2",
                "created_at": now - timedelta(minutes=1),
            },
        ]
    )

    # Seed workspace-isolated activity records.
    mock_db[ACTIVITY_LOGS_COLLECTION].insert_many(
        [
            {
                "_id": "act-a1",
                "workspace_id": ws_a,
                "activity_type": "email_account_connected",
                "description": "Connected a1@gmail.com",
                "created_at": now,
            },
            {
                "_id": "act-b1",
                "workspace_id": ws_b,
                "activity_type": "email_sent",
                "description": "Bob private event 1",
                "created_at": now,
            },
            {
                "_id": "act-b2",
                "workspace_id": ws_b,
                "activity_type": "draft_created",
                "description": "Bob private event 2",
                "created_at": now - timedelta(minutes=5),
            },
        ]
    )

    # User A sees only Workspace A data, even if attempting to override workspace_id in query/headers.
    ov_a = client.get(
        f"/api/v1/dashboard/overview?workspace_id={ws_b}",
        headers={**_auth_header(token_a), "X-Workspace-Id": ws_b},
    )
    assert ov_a.status_code == 200
    assert ov_a.json()["data"]["workspace_id"] == ws_a
    assert ov_a.json()["data"]["statistics"]["connected_accounts"] == {
        "value": 1,
        "available": True,
    }

    acc_a = client.get(
        f"/api/v1/dashboard/connected-accounts?workspace_id={ws_b}",
        headers=_auth_header(token_a),
    )
    assert acc_a.status_code == 200
    assert len(acc_a.json()["data"]) == 1
    assert acc_a.json()["data"][0]["email_address"] == "a1@gmail.com"
    assert "secret-token" not in acc_a.text

    act_a = client.get("/api/v1/dashboard/recent-activity", headers=_auth_header(token_a))
    assert act_a.status_code == 200
    assert act_a.json()["data"]["total"] == 1
    assert act_a.json()["data"]["items"][0]["description"] == "Connected a1@gmail.com"

    # User B sees only Workspace B data and pagination works cleanly.
    ov_b = client.get("/api/v1/dashboard/overview", headers=_auth_header(token_b))
    assert ov_b.json()["data"]["statistics"]["connected_accounts"] == {
        "value": 2,
        "available": True,
    }
    acc_b = client.get("/api/v1/dashboard/connected-accounts", headers=_auth_header(token_b))
    assert len(acc_b.json()["data"]) == 2
    assert "secret-token" not in acc_b.text
    assert "secret-password" not in acc_b.text

    act_b_p1 = client.get(
        "/api/v1/dashboard/recent-activity?limit=1&offset=0",
        headers=_auth_header(token_b),
    ).json()
    act_b_p2 = client.get(
        "/api/v1/dashboard/recent-activity?limit=1&offset=1",
        headers=_auth_header(token_b),
    ).json()
    assert act_b_p1["data"]["total"] == 2
    assert act_b_p1["data"]["items"][0]["id"] == "act-b1"
    assert act_b_p2["data"]["items"][0]["id"] == "act-b2"
