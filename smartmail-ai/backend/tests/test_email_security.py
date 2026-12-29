"""Phase 7 security tests: auth, workspace isolation, sanitization, injection, and idempotency."""

import base64
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.database import db_manager
from app.core.encryption import encrypt_credential
from app.models.collections import (
    DOCUMENTS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
    USERS_COLLECTION,
)
from app.models.enums import (
    CloudinaryDeliveryType,
    CloudinaryResourceType,
    DocumentStatus,
    DocumentUploadStatus,
    EmailAccountStatus,
    EmailProvider,
    SmtpEncryptionType,
)
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"


@pytest.fixture(autouse=True)
def configure_sec_env(monkeypatch):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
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
    ).json()
    db = db_manager.get_database()
    if db is not None and "user" in res:
        db[USERS_COLLECTION].update_one(
            {"_id": res["user"]["id"]},
            {"$set": {"approval_status": "approved"}},
        )
    return res


def _seed_smtp(mock_db, *, account_id: str, workspace_id: str, owner_user_id: str):
    now = utc_now()
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": account_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(EmailProvider.SMTP),
            "email_address": f"{owner_user_id}@company.com",
            "display_name": "Account Owner",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "smtp_host": "smtp.company.com",
            "smtp_port": 587,
            "smtp_encryption": str(SmtpEncryptionType.STARTTLS),
            "smtp_username": f"{owner_user_id}@company.com",
            "encrypted_smtp_password": encrypt_credential(
                "pw", workspace_id=workspace_id, provider="smtp"
            ),
            "connected_at": now,
            "last_validated_at": now,
            "last_error_code": None,
            "created_at": now,
            "updated_at": now,
        }
    )


def _seed_doc(mock_db, *, doc_id: str, workspace_id: str, owner_user_id: str):
    now = utc_now()
    mock_db[DOCUMENTS_COLLECTION].insert_one(
        {
            "_id": doc_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "original_filename": "secret.pdf",
            "file_extension": "pdf",
            "mime_type": "application/pdf",
            "file_size": 512,
            "storage_provider": "cloudinary",
            "cloudinary_asset_id": "asset-sec",
            "cloudinary_public_id": f"smartmail-documents/workspace_{workspace_id}/{doc_id}",
            "cloudinary_resource_type": str(CloudinaryResourceType.IMAGE),
            "cloudinary_delivery_type": str(CloudinaryDeliveryType.AUTHENTICATED),
            "document_status": str(DocumentStatus.AVAILABLE),
            "upload_status": str(DocumentUploadStatus.COMPLETED),
            "is_deleted": False,
            "preview_supported": True,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
    )


def test_unauthenticated_and_invalid_jwt_rejected(client: TestClient):
    assert (
        client.post(
            "/api/v1/emails/send",
            json={
                "email_account_id": "acc-1",
                "to": ["a@example.com"],
                "subject": "Hi",
                "body": "Test",
            },
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/emails/send",
            headers={"Authorization": "Bearer invalid.jwt.token"},
            json={
                "email_account_id": "acc-1",
                "to": ["a@example.com"],
                "subject": "Hi",
                "body": "Test",
            },
        ).status_code
        == 401
    )
    assert client.get("/api/v1/emails/sending-status/some-id").status_code == 401


def test_cross_workspace_account_attachment_and_status_isolation(client: TestClient, mock_db):
    user_a = _register(client, full_name="User A", email="usera@example.com")
    user_b = _register(client, full_name="User B", email="userb@example.com")
    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    _seed_smtp(
        mock_db,
        account_id="acc-a",
        workspace_id=user_a["workspace"]["id"],
        owner_user_id=user_a["user"]["id"],
    )
    _seed_smtp(
        mock_db,
        account_id="acc-b",
        workspace_id=user_b["workspace"]["id"],
        owner_user_id=user_b["user"]["id"],
    )
    _seed_doc(
        mock_db,
        doc_id="doc-b",
        workspace_id=user_b["workspace"]["id"],
        owner_user_id=user_b["user"]["id"],
    )

    # User A cannot send using User B's account
    cross_acc = client.post(
        "/api/v1/emails/send",
        headers=headers_a,
        json={
            "email_account_id": "acc-b",
            "to": ["victim@example.com"],
            "subject": "Cross Account",
            "body": "Body",
            "body_type": "text",
        },
    )
    assert cross_acc.status_code == 404
    assert cross_acc.json()["error"]["code"] == "EMAIL_ACCOUNT_NOT_FOUND"

    # User A cannot attach User B's document
    cross_doc = client.post(
        "/api/v1/emails/send",
        headers=headers_a,
        json={
            "email_account_id": "acc-a",
            "to": ["victim@example.com"],
            "subject": "Cross Doc",
            "body": "Body",
            "body_type": "text",
            "attachments": ["doc-b"],
        },
    )
    assert cross_doc.status_code == 403
    assert cross_doc.json()["error"]["code"] == "ATTACHMENT_ACCESS_DENIED"

    # User A sends an email; User B cannot read User A's sending status
    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock):
        sent_res = client.post(
            "/api/v1/emails/send",
            headers=headers_a,
            json={
                "email_account_id": "acc-a",
                "to": ["client@example.com"],
                "subject": "User A Private Email",
                "body": "Private content",
                "body_type": "text",
            },
        )
    assert sent_res.status_code == 200
    email_id = sent_res.json()["data"]["email_id"]

    cross_status = client.get(f"/api/v1/emails/sending-status/{email_id}", headers=headers_b)
    assert cross_status.status_code == 404
    assert cross_status.json()["error"]["code"] == "EMAIL_RECORD_NOT_FOUND"


def test_header_injection_and_malicious_html_sanitized(client: TestClient, mock_db):
    user = _register(client, full_name="Sec User", email="sec@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp(
        mock_db,
        account_id="acc-sec",
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
    )

    # CRLF header injection in subject & recipient rejected
    assert (
        client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-sec",
                "to": ["ok@example.com"],
                "subject": "Hello\r\nBcc: attacker@evil.com",
                "body": "Hi",
                "body_type": "text",
            },
        ).status_code
        == 422
    )
    inj_rec = client.post(
        "/api/v1/emails/send",
        headers=headers,
        json={
            "email_account_id": "acc-sec",
            "to": ["ok@example.com\r\nBcc: attacker@evil.com"],
            "subject": "Clean Subject",
            "body": "Hi",
            "body_type": "text",
        },
    )
    assert inj_rec.status_code == 400
    assert inj_rec.json()["error"]["code"] == "HEADER_INJECTION_DETECTED"

    # Malicious HTML script/onerror/javascript URI stripped safely
    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock):
        html_res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-sec",
                "to": ["ok@example.com"],
                "subject": "HTML Clean",
                "body": '<p onclick="alert(1)">Hello</p><script>steal()</script><a href="javascript:alert(2)">Click</a>',
                "body_type": "html",
            },
        )
    assert html_res.status_code == 200
    mime_str = smtp_mock.send_message.call_args.args[0].as_string()
    assert "<script" not in mime_str.lower()
    assert "onclick" not in mime_str.lower()
    assert "javascript:" not in mime_str.lower()
    assert "Hello" in mime_str


def test_duplicate_submission_prevented(client: TestClient, mock_db):
    user = _register(client, full_name="Dup User", email="dup@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp(
        mock_db,
        account_id="acc-dup",
        workspace_id=user["workspace"]["id"],
        owner_user_id=user["user"]["id"],
    )

    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    payload = {
        "email_account_id": "acc-dup",
        "to": ["client@example.com"],
        "subject": "Idempotent Subject",
        "body": "<p>Send once</p>",
        "body_type": "html",
        "idempotency_key": "req-key-12345",
    }
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock):
        first = client.post("/api/v1/emails/send", headers=headers, json=payload)
        second = client.post("/api/v1/emails/send", headers=headers, json=payload)

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "DUPLICATE_SUBMISSION"
    smtp_mock.send_message.assert_called_once()
