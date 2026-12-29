"""Phase 7 tests: Gmail API email sending, token refresh, and error mapping."""

import base64
from datetime import timedelta
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.database import db_manager
from app.core.encryption import encrypt_credential
from app.models.collections import (
    EMAIL_ACCOUNTS_COLLECTION,
    EMAIL_HISTORY_COLLECTION,
    USERS_COLLECTION,
)
from app.models.enums import EmailAccountStatus, EmailProvider, EmailSendStatus
from app.services.oauth_providers import OAuthProviderError, OAuthTokenBundle
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"


@pytest.fixture(autouse=True)
def configure_gmail_env(monkeypatch):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-google-secret")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _register(client: TestClient, email: str = "gmail.user@example.com") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Gmail User",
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


def _seed_gmail_account(
    mock_db,
    *,
    workspace_id: str,
    owner_user_id: str,
    expired: bool = False,
):
    now = utc_now()
    expires = now - timedelta(minutes=5) if expired else now + timedelta(minutes=45)
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": "acc-gmail-1",
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(EmailProvider.GMAIL),
            "email_address": "sender.gmail@gmail.com",
            "display_name": "Gmail Sender",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "encrypted_access_token": encrypt_credential(
                "ya29.valid-access", workspace_id=workspace_id, provider="gmail"
            ),
            "encrypted_refresh_token": encrypt_credential(
                "1//valid-refresh", workspace_id=workspace_id, provider="gmail"
            ),
            "token_expires_at": expires,
            "scopes": ["https://www.googleapis.com/auth/gmail.send"],
            "connected_at": now,
            "last_validated_at": now,
            "last_error_code": None,
            "created_at": now,
            "updated_at": now,
        }
    )


def test_gmail_send_success_and_token_refresh(client: TestClient, mock_db):
    user = _register(client)
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_gmail_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
        expired=True,
    )

    mock_http_resp = MagicMock()
    mock_http_resp.status_code = 200
    mock_http_resp.json.return_value = {"id": "gmail-msg-123", "threadId": "thr-1"}

    with (
        patch(
            "app.services.oauth_providers.GmailOAuthClient.refresh_access_token",
            return_value=OAuthTokenBundle(
                access_token="ya29.refreshed-token",
                refresh_token=None,
                expires_in=3600,
                scopes=["https://www.googleapis.com/auth/gmail.send"],
            ),
        ),
        patch("app.services.gmail_sending_service.httpx.Client") as mock_client_cls,
    ):
        mock_client_cls.return_value.__enter__.return_value.post.return_value = mock_http_resp
        res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-gmail-1",
                "to": ["alice@example.com", "bob@example.com"],
                "cc": ["carol@example.com"],
                "bcc": ["secret@example.com"],
                "subject": "Gmail API Test",
                "body": "<p>Hello via Gmail</p>",
                "body_type": "html",
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["data"]["provider"] == "gmail"
    assert body["data"]["provider_message_id"] == "gmail-msg-123"
    assert body["data"]["status"] == "sent"
    assert "ya29" not in res.text
    assert "1//valid-refresh" not in res.text

    record = mock_db[EMAIL_HISTORY_COLLECTION].find_one({"_id": body["data"]["email_id"]})
    assert record is not None
    assert record["status"] == str(EmailSendStatus.SENT)


def test_gmail_revoked_credentials_and_rate_limit_errors(client: TestClient, mock_db):
    user = _register(client, email="gmail.err@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_gmail_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
        expired=True,
    )

    # Expired + revoked refresh token -> EMAIL_ACCOUNT_REAUTH_REQUIRED
    with patch(
        "app.services.oauth_providers.GmailOAuthClient.refresh_access_token",
        side_effect=OAuthProviderError("Token revoked", error_code="invalid_grant", is_revoked=True),
    ):
        revoked_res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-gmail-1",
                "to": ["alice@example.com"],
                "subject": "Revoked",
                "body": "Body",
                "body_type": "text",
            },
        )
    assert revoked_res.status_code == 401
    assert revoked_res.json()["error"]["code"] == "EMAIL_ACCOUNT_REAUTH_REQUIRED"

    # Re-seed connected account and test Gmail 429 quota error
    mock_db[EMAIL_ACCOUNTS_COLLECTION].delete_many({})
    _seed_gmail_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
        expired=False,
    )
    mock_429 = MagicMock()
    mock_429.status_code = 429
    mock_429.json.return_value = {"error": {"errors": [{"reason": "rateLimitExceeded"}]}}
    with patch("app.services.gmail_sending_service.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.return_value = mock_429
        quota_res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-gmail-1",
                "to": ["alice@example.com"],
                "subject": "Quota",
                "body": "Body",
                "body_type": "text",
            },
        )
    assert quota_res.status_code == 429
    assert quota_res.json()["error"]["code"] == "PROVIDER_RATE_LIMIT"


def test_gmail_send_individually_dispatches_one_email_per_recipient(client: TestClient, mock_db):
    user = _register(client, email="gmail.indiv@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_gmail_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
        expired=False,
    )

    sent_raw_messages: list[str] = []

    def fake_post(url, *, headers=None, json=None):
        _ = (url, headers)
        raw_bytes = base64.urlsafe_b64decode(json["raw"].encode("ascii"))
        sent_raw_messages.append(raw_bytes.decode("utf-8"))
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {"id": f"gmail-indiv-{len(sent_raw_messages)}"}
        return resp

    with patch("app.services.gmail_sending_service.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.side_effect = fake_post
        res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-gmail-1",
                "to": [
                    "one@example.com",
                    "two@example.com",
                    "three@example.com",
                    "four@example.com",
                ],
                "cc": [],
                "bcc": [],
                "subject": "Individual 1-to-1 Test",
                "body": "Hello",
                "body_type": "text",
                "send_individually": True,
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["data"]["recipient_count"] == 4
    assert len(sent_raw_messages) == 4
    assert "To: one@example.com" in sent_raw_messages[0]
    assert "two@example.com" not in sent_raw_messages[0]
    assert "To: four@example.com" in sent_raw_messages[3]
    assert "one@example.com" not in sent_raw_messages[3]

    # Also test bulk endpoint with send_individually=True (batch_size=1) & full history recording
    sent_raw_messages.clear()
    with patch("app.services.gmail_sending_service.httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value.post.side_effect = fake_post
        bulk_res = client.post(
            "/api/v1/emails/send-bulk",
            headers=headers,
            json={
                "email_account_id": "acc-gmail-1",
                "to": [
                    "a@example.com",
                    "b@example.com",
                    "c@example.com",
                    "d@example.com",
                ],
                "cc": [],
                "bcc": [],
                "subject": "Individual Bulk Test",
                "body": "Hello",
                "body_type": "text",
                "send_individually": True,
            },
        )

    assert bulk_res.status_code == 200
    initial_job = bulk_res.json()["data"]
    assert initial_job["batch_size"] == 1
    assert initial_job["total_batches"] == 4

    status_res = client.get(
        f"/api/v1/emails/bulk-status/{initial_job['job_id']}", headers=headers
    )
    assert status_res.status_code == 200
    job = status_res.json()["data"]
    assert job["recipients_sent"] == 4
    assert job["recipients_failed"] == 0
    assert len(sent_raw_messages) == 4

    history_doc = mock_db[EMAIL_HISTORY_COLLECTION].find_one({"_id": job["job_id"]})
    assert history_doc is not None
    assert history_doc["to"] == [
        "a@example.com",
        "b@example.com",
        "c@example.com",
        "d@example.com",
    ]
