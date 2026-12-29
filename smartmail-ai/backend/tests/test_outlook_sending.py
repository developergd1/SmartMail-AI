"""Phase 7 tests: Microsoft Graph Outlook email sending, throttling, and auth errors."""

import base64
from datetime import timedelta
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.database import db_manager
from app.core.encryption import encrypt_credential
from app.models.collections import EMAIL_ACCOUNTS_COLLECTION, USERS_COLLECTION
from app.models.enums import EmailAccountStatus, EmailProvider
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"


@pytest.fixture(autouse=True)
def configure_outlook_env(monkeypatch):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "test-ms-id")
    monkeypatch.setenv("MICROSOFT_CLIENT_SECRET", "test-ms-secret")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _register(client: TestClient, email: str = "outlook.user@example.com") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Outlook User",
            "email": email,
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
        },
    ).json()
    db = db_manager.get_database()
    if db is not None and "user" in res:
        db[USERS_COLLECTION].update_one(
            {"_id": res["user"]["id"]},
            {"$set": {"approval_status": "approved"}},
        )
    return res


def _seed_outlook_account(mock_db, *, workspace_id: str, owner_user_id: str):
    now = utc_now()
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": "acc-outlook-1",
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(EmailProvider.OUTLOOK),
            "email_address": "sender@outlook.com",
            "display_name": "Outlook Sender",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "encrypted_access_token": encrypt_credential(
                "ms-access-token", workspace_id=workspace_id, provider="outlook"
            ),
            "encrypted_refresh_token": encrypt_credential(
                "ms-refresh-token", workspace_id=workspace_id, provider="outlook"
            ),
            "token_expires_at": now + timedelta(minutes=45),
            "scopes": ["Mail.Send", "User.Read"],
            "connected_at": now,
            "last_validated_at": now,
            "last_error_code": None,
            "created_at": now,
            "updated_at": now,
        }
    )


def test_outlook_send_success(client: TestClient, mock_db):
    user = _register(client)
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_outlook_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
    )

    mock_202 = MagicMock()
    mock_202.status_code = 202
    mock_202.headers = {"request-id": "graph-req-999"}

    with patch("app.services.outlook_sending_service.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.return_value = mock_202
        res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-outlook-1",
                "to": ["team@example.com"],
                "cc": ["lead@example.com"],
                "bcc": ["audit@example.com"],
                "subject": "Outlook Dispatch",
                "body": "<p>Hello via Outlook</p>",
                "body_type": "html",
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["data"]["provider"] == "outlook"
    assert body["data"]["provider_message_id"] == "graph-req-999"
    assert body["data"]["status"] == "sent"
    assert "ms-access-token" not in res.text


def test_outlook_invalid_token_permission_error_and_throttling(client: TestClient, mock_db):
    user = _register(client, email="outlook.err@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_outlook_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
    )

    # 401 InvalidAuthenticationToken
    mock_401 = MagicMock()
    mock_401.status_code = 401
    mock_401.json.return_value = {"error": {"code": "InvalidAuthenticationToken"}}
    with patch("app.services.outlook_sending_service.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.return_value = mock_401
        r401 = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-outlook-1",
                "to": ["a@example.com"],
                "subject": "Auth Fail",
                "body": "Body",
                "body_type": "text",
            },
        )
    assert r401.status_code == 401
    assert r401.json()["error"]["code"] == "EMAIL_ACCOUNT_REAUTH_REQUIRED"

    # Re-seed connected account for permission & throttling checks
    mock_db[EMAIL_ACCOUNTS_COLLECTION].delete_many({})
    _seed_outlook_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
    )

    mock_403 = MagicMock()
    mock_403.status_code = 403
    mock_403.json.return_value = {"error": {"code": "ErrorAccessDenied"}}
    with patch("app.services.outlook_sending_service.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.return_value = mock_403
        r403 = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-outlook-1",
                "to": ["a@example.com"],
                "subject": "Perm Fail",
                "body": "Body",
                "body_type": "text",
            },
        )
    assert r403.status_code == 403
    assert r403.json()["error"]["code"] == "EMAIL_ACCOUNT_REAUTH_REQUIRED"

    mock_db[EMAIL_ACCOUNTS_COLLECTION].delete_many({})
    _seed_outlook_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
    )
    mock_429 = MagicMock()
    mock_429.status_code = 429
    mock_429.json.return_value = {"error": {"code": "ApplicationThrottled"}}
    with patch("app.services.outlook_sending_service.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.return_value = mock_429
        r429 = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-outlook-1",
                "to": ["a@example.com"],
                "subject": "Throttle",
                "body": "Body",
                "body_type": "text",
            },
        )
    assert r429.status_code == 429
    assert r429.json()["error"]["code"] == "PROVIDER_RATE_LIMIT"
