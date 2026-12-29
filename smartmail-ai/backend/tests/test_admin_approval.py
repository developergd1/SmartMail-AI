"""Tests for admin approval gate and strict Super Admin panel isolation."""

from fastapi.testclient import TestClient

from app.core.bootstrap import bootstrap_super_admin
from app.core.config import get_settings
from app.core.security import hash_password
from app.models.collections import USERS_COLLECTION, WORKSPACES_COLLECTION
from app.models.enums import AccountStatus, AccountType, ApprovalStatus
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_unapproved_user_cannot_access_features_until_admin_approves(
    client: TestClient, mock_db
):
    bootstrap_super_admin(mock_db)
    settings = get_settings()

    # 1. User registers -> starts as pending approval.
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Pending User",
            "email": "pending.user@example.com",
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
            "company_name": "Pending Corp",
        },
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert reg_data["user"]["approval_status"] == "pending"
    assert reg_data["user"]["approval_requested_at"] is not None
    user_id = reg_data["user"]["id"]
    user_token = reg_data["access_token"]

    # /auth/me still works so frontend can display pending status and poll.
    me_res = client.get("/api/v1/auth/me", headers=_auth(user_token))
    assert me_res.status_code == 200
    assert me_res.json()["user"]["approval_status"] == "pending"

    # All workspace feature endpoints are strictly blocked with 403.
    blocked_endpoints = [
        ("GET", "/api/v1/dashboard/overview"),
        ("GET", "/api/v1/users/me"),
        ("GET", "/api/v1/workspace"),
        ("GET", "/api/v1/documents"),
        ("GET", "/api/v1/email-accounts"),
        ("GET", "/api/v1/email-history"),
        ("GET", "/api/v1/ai-assistant/conversations"),
        ("GET", "/api/v1/campaigns"),
    ]
    for method, path in blocked_endpoints:
        resp = client.request(method, path, headers=_auth(user_token))
        assert resp.status_code == 403, f"Expected 403 for {method} {path}, got {resp.status_code}"
        assert "pending admin approval" in resp.json()["detail"].lower()

    # Normal user cannot self-approve or access admin endpoints.
    assert (
        client.get("/api/v1/admin/approvals", headers=_auth(user_token)).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/admin/users/{user_id}/approval",
            headers=_auth(user_token),
            json={"approval_status": "approved"},
        ).status_code
        == 403
    )

    # 2. Super Admin logs in and sees the pending approval request.
    adm_login = client.post(
        "/api/v1/auth/login",
        json={
            "email": settings.super_admin_email,
            "password": settings.super_admin_password,
        },
    )
    assert adm_login.status_code == 200
    adm_token = adm_login.json()["access_token"]

    # Super Admin is strictly restricted from user profile / workspace features.
    for path in (
        "/api/v1/users/me",
        "/api/v1/workspace",
        "/api/v1/dashboard/overview",
        "/api/v1/documents",
    ):
        assert client.get(path, headers=_auth(adm_token)).status_code == 403

    approvals = client.get("/api/v1/admin/approvals", headers=_auth(adm_token))
    assert approvals.status_code == 200
    pending_list = approvals.json()
    assert len(pending_list) == 1
    assert pending_list[0]["id"] == user_id
    assert pending_list[0]["approval_status"] == "pending"

    # 3. Admin approves the user -> feature access unlocks immediately.
    approve_res = client.patch(
        f"/api/v1/admin/users/{user_id}/approval",
        headers=_auth(adm_token),
        json={"approval_status": "approved"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["approval_status"] == "approved"
    assert approve_res.json()["approved_at"] is not None

    # Pending queue is now empty.
    assert client.get("/api/v1/admin/approvals", headers=_auth(adm_token)).json() == []

    # User immediately accesses features without needing to re-register.
    assert (
        client.get("/api/v1/dashboard/overview", headers=_auth(user_token)).status_code
        == 200
    )
    assert client.get("/api/v1/users/me", headers=_auth(user_token)).status_code == 200

    # 4. Admin rejects/revokes approval -> features lock again and user can re-request.
    reject_res = client.patch(
        f"/api/v1/admin/users/{user_id}/approval",
        headers=_auth(adm_token),
        json={"approval_status": "rejected", "note": "Verification needed"},
    )
    assert reject_res.status_code == 200
    assert reject_res.json()["approval_status"] == "rejected"

    rejected_dash = client.get(
        "/api/v1/dashboard/overview", headers=_auth(user_token)
    )
    assert rejected_dash.status_code == 403
    assert "declined" in rejected_dash.json()["detail"].lower()

    # User submits a new approval request -> returns to pending queue.
    re_req = client.post("/api/v1/auth/request-approval", headers=_auth(user_token))
    assert re_req.status_code == 200
    assert re_req.json()["user"]["approval_status"] == "pending"
    assert (
        len(client.get("/api/v1/admin/approvals", headers=_auth(adm_token)).json())
        == 1
    )


def test_legacy_unapproved_user_login_triggers_pending_approval(
    client: TestClient, mock_db
):
    bootstrap_super_admin(mock_db)
    settings = get_settings()
    now = utc_now()

    # Seed a legacy user document created without approval_status field.
    mock_db[WORKSPACES_COLLECTION].insert_one(
        {
            "_id": "ws-legacy-1",
            "owner_user_id": "user-legacy-1",
            "workspace_name": "Legacy Workspace",
            "status": str(AccountStatus.ACTIVE),
            "created_at": now,
            "updated_at": now,
        }
    )
    mock_db[USERS_COLLECTION].insert_one(
        {
            "_id": "user-legacy-1",
            "full_name": "Legacy User",
            "email": "legacy@example.com",
            "password_hash": hash_password(STRONG_PW),
            "account_type": str(AccountType.USER),
            "workspace_id": "ws-legacy-1",
            "company_name": "Legacy Co",
            "status": str(AccountStatus.ACTIVE),
            "created_at": now,
            "updated_at": now,
            "last_login_at": None,
        }
    )

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "legacy@example.com", "password": STRONG_PW},
    )
    assert login_res.status_code == 200
    data = login_res.json()
    assert data["user"]["approval_status"] == "pending"
    assert data["user"]["approval_requested_at"] is not None

    # Blocked from dashboard until admin approves.
    assert (
        client.get(
            "/api/v1/dashboard/overview", headers=_auth(data["access_token"])
        ).status_code
        == 403
    )

    # Admin sees legacy user in pending approvals queue.
    adm_token = client.post(
        "/api/v1/auth/login",
        json={
            "email": settings.super_admin_email,
            "password": settings.super_admin_password,
        },
    ).json()["access_token"]
    approvals = client.get("/api/v1/admin/approvals", headers=_auth(adm_token)).json()
    assert [item["id"] for item in approvals] == ["user-legacy-1"]


def test_super_admin_bootstrap_syncs_updated_credentials(
    client: TestClient, mock_db, monkeypatch
):
    bootstrap_super_admin(mock_db)

    monkeypatch.setenv("SUPER_ADMIN_EMAIL", "admin@growthindia.co")
    monkeypatch.setenv("SUPER_ADMIN_PASSWORD", "Admin@growthindia")
    get_settings.cache_clear()
    try:
        assert bootstrap_super_admin(mock_db) is False
        login_res = client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@growthindia.co",
                "password": "Admin@growthindia",
            },
        )
        assert login_res.status_code == 200
        assert login_res.json()["user"]["account_type"] == "super_admin"
    finally:
        get_settings.cache_clear()


def test_admin_can_monitor_platform_and_per_user_activity(
    client: TestClient, mock_db
):
    bootstrap_super_admin(mock_db)
    settings = get_settings()

    # Register user and login to generate auth activity events
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Activity User",
            "email": "activity.user@example.com",
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
        },
    ).json()
    user_id = reg["user"]["id"]
    user_token = reg["access_token"]

    # Normal user is blocked from admin activity endpoints
    assert (
        client.get("/api/v1/admin/activity", headers=_auth(user_token)).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/admin/users/{user_id}/activity", headers=_auth(user_token)
        ).status_code
        == 403
    )

    adm_token = client.post(
        "/api/v1/auth/login",
        json={
            "email": settings.super_admin_email,
            "password": settings.super_admin_password,
        },
    ).json()["access_token"]

    # Approve user, then user updates profile and signs in
    assert (
        client.patch(
            f"/api/v1/admin/users/{user_id}/approval",
            headers=_auth(adm_token),
            json={"approval_status": "approved"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            "/api/v1/users/me",
            headers=_auth(user_token),
            json={"full_name": "Activity User Updated"},
        ).status_code
        == 200
    )
    client.post(
        "/api/v1/auth/login",
        json={"email": "activity.user@example.com", "password": STRONG_PW},
    )

    # Admin checks global feed
    feed_res = client.get("/api/v1/admin/activity", headers=_auth(adm_token))
    assert feed_res.status_code == 200
    feed = feed_res.json()
    assert feed["total"] >= 3
    types = {item["activity_type"] for item in feed["items"]}
    assert {"user_registered", "profile_updated", "user_logged_in"}.issubset(types)

    # Filter by activity_type
    login_feed = client.get(
        "/api/v1/admin/activity?activity_type=user_logged_in",
        headers=_auth(adm_token),
    )
    assert login_feed.status_code == 200
    assert all(
        item["activity_type"] == "user_logged_in"
        for item in login_feed.json()["items"]
    )

    # Per-user activity summary & workspace stats
    user_act_res = client.get(
        f"/api/v1/admin/users/{user_id}/activity",
        headers=_auth(adm_token),
    )
    assert user_act_res.status_code == 200
    user_act = user_act_res.json()
    assert user_act["user"]["id"] == user_id
    assert user_act["stats"]["total_activities"] >= 3
    assert len(user_act["items"]) >= 3

    # Register a second user and confirm per-user endpoint stays strictly isolated
    reg_b = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Other User",
            "email": "other.user@example.com",
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
        },
    ).json()
    user_b_id = reg_b["user"]["id"]

    user_a_only = client.get(
        f"/api/v1/admin/users/{user_id}/activity",
        headers=_auth(adm_token),
    ).json()
    assert all(item["user_id"] == user_id for item in user_a_only["items"])

    user_b_only = client.get(
        f"/api/v1/admin/users/{user_b_id}/activity",
        headers=_auth(adm_token),
    ).json()
    assert len(user_b_only["items"]) >= 1
    assert all(item["user_id"] == user_b_id for item in user_b_only["items"])
