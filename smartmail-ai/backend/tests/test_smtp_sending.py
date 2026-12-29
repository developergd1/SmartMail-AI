"""Phase 7 tests: Custom SMTP email sending, BCC header privacy, auth, TLS, and connection errors."""

import base64
import smtplib
import ssl
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.database import db_manager
from app.core.encryption import encrypt_credential
from app.models.collections import EMAIL_ACCOUNTS_COLLECTION, USERS_COLLECTION
from app.models.enums import EmailAccountStatus, EmailProvider, SmtpEncryptionType
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"


@pytest.fixture(autouse=True)
def configure_smtp_env(monkeypatch):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _register(client: TestClient, email: str = "smtp.user@example.com") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "SMTP User",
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


def _seed_smtp_account(
    mock_db,
    *,
    workspace_id: str,
    owner_user_id: str,
    encryption: SmtpEncryptionType = SmtpEncryptionType.STARTTLS,
    port: int = 587,
):
    now = utc_now()
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": "acc-smtp-1",
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(EmailProvider.SMTP),
            "email_address": "mailer@domain.com",
            "display_name": "Domain Mailer",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "smtp_host": "smtp.domain.com",
            "smtp_port": port,
            "smtp_encryption": str(encryption),
            "smtp_username": "mailer@domain.com",
            "encrypted_smtp_password": encrypt_credential(
                "super-secret-smtp-pass", workspace_id=workspace_id, provider="smtp"
            ),
            "connected_at": now,
            "last_validated_at": now,
            "last_error_code": None,
            "created_at": now,
            "updated_at": now,
        }
    )


def test_smtp_send_success_and_bcc_header_omitted(client: TestClient, mock_db):
    user = _register(client)
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
    )

    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock):
        res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": ["user1@example.com"],
                "cc": ["manager@example.com"],
                "bcc": ["audit@example.com"],
                "subject": "SMTP Test",
                "body": "<p>Hello SMTP</p>",
                "body_type": "html",
            },
        )

    assert res.status_code == 200
    assert res.json()["data"]["status"] == "sent"
    assert "super-secret-smtp-pass" not in res.text

    sent_msg = smtp_mock.send_message.call_args.args[0]
    to_addrs = smtp_mock.send_message.call_args.kwargs["to_addrs"]
    assert sent_msg["Bcc"] is None
    assert "audit@example.com" not in sent_msg.as_string()
    assert set(to_addrs) == {"user1@example.com", "manager@example.com", "audit@example.com"}


def test_smtp_auth_connection_and_tls_failures(client: TestClient, mock_db):
    user = _register(client, email="smtp.err@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp_account(
        mock_db,
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
    )

    # Invalid SMTP credentials
    auth_fail_mock = MagicMock()
    auth_fail_mock.login.side_effect = smtplib.SMTPAuthenticationError(535, b"Bad credentials")
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=auth_fail_mock):
        auth_res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": ["a@example.com"],
                "subject": "Auth Fail",
                "body": "Body",
                "body_type": "text",
            },
        )
    assert auth_res.status_code == 401
    assert auth_res.json()["error"]["code"] == "SMTP_AUTH_FAILED"

    # Connection failure
    with patch(
        "app.services.smtp_sending_service.smtplib.SMTP",
        side_effect=OSError("Connection refused"),
    ):
        conn_res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": ["a@example.com"],
                "subject": "Conn Fail",
                "body": "Body",
                "body_type": "text",
            },
        )
    assert conn_res.status_code == 502
    assert conn_res.json()["error"]["code"] == "PROVIDER_UNAVAILABLE"

    # TLS failure
    tls_fail_mock = MagicMock()
    tls_fail_mock.starttls.side_effect = ssl.SSLError("CERTIFICATE_VERIFY_FAILED")
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=tls_fail_mock):
        tls_res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": ["a@example.com"],
                "subject": "TLS Fail",
                "body": "Body",
                "body_type": "text",
            },
        )
    assert tls_res.status_code == 502
    assert tls_res.json()["error"]["code"] == "SMTP_TLS_FAILED"
