"""Phase 8 tests: Email History listing, search, filters, sorting, drafts, detail view, and isolation."""

import base64
from datetime import timedelta
import smtplib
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
def configure_history_env(monkeypatch):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "test-cld-secret")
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


def _seed_smtp(mock_db, *, account_id: str, workspace_id: str, owner_user_id: str, email_addr: str = "sender@company.com"):
    now = utc_now()
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": account_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(EmailProvider.SMTP),
            "email_address": email_addr,
            "display_name": "Company Mailer",
            "account_status": str(EmailAccountStatus.CONNECTED),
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


def _seed_doc(mock_db, *, doc_id: str, workspace_id: str, owner_user_id: str, filename: str = "proposal.pdf"):
    now = utc_now()
    mock_db[DOCUMENTS_COLLECTION].insert_one(
        {
            "_id": doc_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "original_filename": filename,
            "file_extension": "pdf",
            "mime_type": "application/pdf",
            "file_size": 2048,
            "storage_provider": "cloudinary",
            "cloudinary_asset_id": f"asset-{doc_id}",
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


def test_email_history_endpoints_require_auth(client: TestClient):
    assert client.get("/api/v1/email-history").status_code == 401
    assert client.get("/api/v1/email-history/summary").status_code == 401
    assert client.get("/api/v1/email-history/some-id").status_code == 401
    assert client.post("/api/v1/email-history/drafts", json={"subject": "Draft"}).status_code == 401
    assert client.delete("/api/v1/email-history/some-id").status_code == 401


def test_draft_create_update_promote_to_send_and_delete(client: TestClient, mock_db):
    user = _register(client, full_name="Aman", email="aman.hist@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    ws_id = user["workspace"]["id"]
    uid = user["user"]["id"]

    _seed_smtp(mock_db, account_id="acc-1", workspace_id=ws_id, owner_user_id=uid)
    _seed_doc(mock_db, doc_id="doc-1", workspace_id=ws_id, owner_user_id=uid)

    # 1. Create draft with malicious script tag (should be sanitized)
    create_res = client.post(
        "/api/v1/email-history/drafts",
        headers=headers,
        json={
            "email_account_id": "acc-1",
            "to": ["alice@example.com"],
            "cc": ["bob@example.com"],
            "bcc": ["hidden@example.com"],
            "subject": "Alpha Draft",
            "body": "<p>Initial draft</p><script>alert(1)</script>",
            "body_type": "html",
            "attachments": ["doc-1"],
        },
    )
    assert create_res.status_code == 201
    draft = create_res.json()["data"]
    draft_id = draft["email_id"]
    assert draft["status"] == "draft"
    assert draft["bcc"] == ["hidden@example.com"]
    assert "<script" not in draft["body_content"].lower()
    assert draft["attachments"][0]["filename"] == "proposal.pdf"

    # 2. Update draft
    upd_res = client.put(
        f"/api/v1/email-history/drafts/{draft_id}",
        headers=headers,
        json={
            "email_account_id": "acc-1",
            "to": ["alice@example.com"],
            "cc": [],
            "bcc": ["hidden@example.com"],
            "subject": "Alpha Draft Updated",
            "body": "<p>Ready to send</p>",
            "body_type": "html",
            "attachments": ["doc-1"],
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["data"]["subject"] == "Alpha Draft Updated"

    # 3. Promote draft to sent email via POST /api/v1/emails/send
    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    with (
        patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock),
        patch(
            "app.services.cloudinary_storage_service.CloudinaryStorageService.generate_signed_delivery_url",
            return_value=("https://res.cloudinary.com/signed/proposal.pdf", 1800000000),
        ),
        patch(
            "app.services.attachment_service.AttachmentService._download_bytes_bounded",
            return_value=b"%PDF-1.4\ncontent",
        ),
    ):
        send_res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-1",
                "to": ["alice@example.com"],
                "cc": [],
                "bcc": ["hidden@example.com"],
                "subject": "Alpha Draft Updated",
                "body": "<p>Ready to send</p>",
                "body_type": "html",
                "attachments": ["doc-1"],
                "draft_id": draft_id,
            },
        )
    assert send_res.status_code == 200
    assert send_res.json()["data"]["email_id"] == draft_id

    # 4. Detail view after sending hides raw BCC list, shows delivery = accepted
    detail_res = client.get(f"/api/v1/email-history/{draft_id}", headers=headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()["data"]
    assert detail["status"] == "sent"
    assert detail["bcc"] is None
    assert detail["bcc_count"] == 1
    assert detail["sender_email"] == "sender@company.com"
    assert detail["delivery"]["status"] == "accepted"

    # 5. Check delivery endpoint updates last_checked_at honestly without claiming "delivered"
    chk_res = client.post(f"/api/v1/email-history/{draft_id}/check-delivery", headers=headers)
    assert chk_res.status_code == 200
    assert chk_res.json()["data"]["delivery"]["status"] == "accepted"
    assert chk_res.json()["data"]["delivery"]["last_checked_at"] is not None

    # 6. Summary shows 1 sent, 0 drafts
    sum_res = client.get("/api/v1/email-history/summary", headers=headers)
    assert sum_res.status_code == 200
    assert sum_res.json()["data"]["sent"] == 1
    assert sum_res.json()["data"]["draft"] == 0

    # 7. Delete record -> soft-deleted and hidden
    del_res = client.delete(f"/api/v1/email-history/{draft_id}", headers=headers)
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/email-history/{draft_id}", headers=headers).status_code == 404


def test_history_search_filter_sort_pagination_and_workspace_isolation(client: TestClient, mock_db):
    user_a = _register(client, full_name="User A", email="usera.hist@example.com")
    user_b = _register(client, full_name="User B", email="userb.hist@example.com")
    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    _seed_smtp(mock_db, account_id="acc-a", workspace_id=user_a["workspace"]["id"], owner_user_id=user_a["user"]["id"])

    # Create 1 sent, 1 failed, 1 draft for User A
    smtp_ok = MagicMock()
    smtp_ok.send_message.return_value = {}
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_ok):
        sent_r = client.post(
            "/api/v1/emails/send",
            headers=headers_a,
            json={
                "email_account_id": "acc-a",
                "to": ["partner@acme.com"],
                "subject": "Quarterly Invoice",
                "body": "<p>Invoice attached</p>",
                "body_type": "html",
            },
        )
    assert sent_r.status_code == 200
    sent_id = sent_r.json()["data"]["email_id"]

    smtp_fail = MagicMock()
    smtp_fail.login.side_effect = smtplib.SMTPAuthenticationError(535, b"Bad auth")
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_fail):
        fail_r = client.post(
            "/api/v1/emails/send",
            headers=headers_a,
            json={
                "email_account_id": "acc-a",
                "to": ["broken@acme.com"],
                "subject": "Budget Report",
                "body": "Body text",
                "body_type": "text",
            },
        )
    assert fail_r.status_code == 401

    draft_r = client.post(
        "/api/v1/email-history/drafts",
        headers=headers_a,
        json={
            "email_account_id": "acc-a",
            "to": ["draft@acme.com"],
            "subject": "Annual Roadmap",
            "body": "<p>Roadmap notes</p>",
            "body_type": "html",
        },
    )
    assert draft_r.status_code == 201

    # Filter by status=failed
    failed_list = client.get("/api/v1/email-history?status=failed", headers=headers_a)
    assert failed_list.status_code == 200
    assert failed_list.json()["data"]["total"] == 1
    assert failed_list.json()["data"]["items"][0]["subject"] == "Budget Report"
    assert failed_list.json()["data"]["counts"] == {
        "total": 3,
        "sent": 1,
        "draft": 1,
        "failed": 1,
        "sending": 0,
    }

    # Search by recipient/subject
    search_res = client.get("/api/v1/email-history?search=Invoice", headers=headers_a)
    assert search_res.status_code == 200
    assert search_res.json()["data"]["total"] == 1

    # Sort by subject asc + pagination limit=2
    page1 = client.get(
        "/api/v1/email-history?sort_by=subject&sort_order=asc&page=1&limit=2",
        headers=headers_a,
    )
    assert page1.status_code == 200
    p1_data = page1.json()["data"]
    assert p1_data["total"] == 3
    assert p1_data["total_pages"] == 2
    assert [i["subject"] for i in p1_data["items"]] == [
        "Annual Roadmap",
        "Budget Report",
    ]

    # Date filter sanity check (future date_from returns 0)
    future_iso = (utc_now() + timedelta(days=2)).isoformat()
    empty_date = client.get(
        "/api/v1/email-history",
        params={"date_from": future_iso},
        headers=headers_a,
    )
    assert empty_date.status_code == 200
    assert empty_date.json()["data"]["total"] == 0

    # Cross-workspace isolation: User B sees 0 records and 404 on User A's email
    list_b = client.get("/api/v1/email-history", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["data"]["total"] == 0
    assert client.get(f"/api/v1/email-history/{sent_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/email-history/{sent_id}", headers=headers_b).status_code == 404
    assert (
        client.post(f"/api/v1/email-history/{sent_id}/check-delivery", headers=headers_b).status_code
        == 404
    )
