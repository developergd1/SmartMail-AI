"""Phase 7 tests: core email sending orchestration, validation, attachments, and history."""

import base64
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError
import pytest

from app.core.config import get_settings
from app.core.database import db_manager
from app.core.encryption import encrypt_credential
from app.models.collections import (
    DOCUMENTS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
    EMAIL_HISTORY_COLLECTION,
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
def configure_sending_env(monkeypatch):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-google-secret")
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "test-ms-client-id")
    monkeypatch.setenv("MICROSOFT_CLIENT_SECRET", "test-ms-secret")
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


def _seed_smtp_account(mock_db, *, workspace_id: str, owner_user_id: str, account_id: str = "acc-smtp-1"):
    now = utc_now()
    enc_pw = encrypt_credential("smtp-secret-pw", workspace_id=workspace_id, provider="smtp")
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": account_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(EmailProvider.SMTP),
            "email_address": "sender@company.com",
            "display_name": "Sender Name",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "smtp_host": "smtp.company.com",
            "smtp_port": 587,
            "smtp_encryption": str(SmtpEncryptionType.STARTTLS),
            "smtp_username": "sender@company.com",
            "encrypted_smtp_password": enc_pw,
            "connected_at": now,
            "last_validated_at": now,
            "last_error_code": None,
            "created_at": now,
            "updated_at": now,
        }
    )


def _seed_document(
    mock_db,
    *,
    doc_id: str,
    workspace_id: str,
    owner_user_id: str,
    filename: str = "report.pdf",
    ext: str = "pdf",
    mime: str = "application/pdf",
    size: int = 1024,
):
    now = utc_now()
    mock_db[DOCUMENTS_COLLECTION].insert_one(
        {
            "_id": doc_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "original_filename": filename,
            "file_extension": ext,
            "mime_type": mime,
            "file_size": size,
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


def test_send_validation_errors(client: TestClient, mock_db):
    user = _register(client, full_name="Aman", email="aman@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp_account(mock_db, workspace_id=user["workspace"]["id"], owner_user_id=user["user"]["id"])

    # Missing recipients
    res_no_rec = client.post(
        "/api/v1/emails/send",
        headers=headers,
        json={
            "email_account_id": "acc-smtp-1",
            "to": [],
            "subject": "Hello",
            "body": "Body text",
            "body_type": "text",
        },
    )
    assert res_no_rec.status_code == 400
    assert res_no_rec.json()["error"]["code"] == "RECIPIENT_REQUIRED"

    # Invalid recipient
    res_bad_email = client.post(
        "/api/v1/emails/send",
        headers=headers,
        json={
            "email_account_id": "acc-smtp-1",
            "to": ["not-an-email"],
            "subject": "Hello",
            "body": "Body text",
            "body_type": "text",
        },
    )
    assert res_bad_email.status_code == 400
    assert res_bad_email.json()["error"]["code"] == "INVALID_RECIPIENT"

    # Empty subject & empty body rejected by Pydantic
    assert (
        client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": ["ok@example.com"],
                "subject": "   ",
                "body": "Hello",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": ["ok@example.com"],
                "subject": "Hello",
                "body": "   ",
            },
        ).status_code
        == 422
    )


def test_duplicate_recipients_deduplicated_and_bcc_preserved(client: TestClient, mock_db):
    user = _register(client, full_name="Aman", email="aman.dedup@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp_account(mock_db, workspace_id=user["workspace"]["id"], owner_user_id=user["user"]["id"])

    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock):
        res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": ["User1@example.com", "user1@example.com"],
                "cc": ["user1@example.com", "manager@example.com"],
                "bcc": ["manager@example.com", "audit@example.com"],
                "subject": "Dedup Check",
                "body": "<p>Hello</p>",
                "body_type": "html",
            },
        )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["recipient_count"] == 3

    status_res = client.get(f"/api/v1/emails/sending-status/{data['email_id']}", headers=headers)
    assert status_res.status_code == 200
    status_data = status_res.json()["data"]
    assert status_data["to"] == ["user1@example.com"]
    assert status_data["cc"] == ["manager@example.com"]
    assert status_data["bcc_count"] == 1
    assert "bcc" not in status_data


def test_send_with_valid_and_invalid_attachments(client: TestClient, mock_db):
    user = _register(client, full_name="Aman", email="aman.att@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    ws_id = user["workspace"]["id"]
    uid = user["user"]["id"]
    _seed_smtp_account(mock_db, workspace_id=ws_id, owner_user_id=uid)
    _seed_document(mock_db, doc_id="doc-ok", workspace_id=ws_id, owner_user_id=uid, size=1024)
    _seed_document(
        mock_db,
        doc_id="doc-bad-ext",
        workspace_id=ws_id,
        owner_user_id=uid,
        filename="malware.exe",
        ext="exe",
        mime="application/octet-stream",
    )

    # Unsupported attachment rejected
    bad_res = client.post(
        "/api/v1/emails/send",
        headers=headers,
        json={
            "email_account_id": "acc-smtp-1",
            "to": ["client@example.com"],
            "subject": "Attachment Check",
            "body": "See attached",
            "body_type": "text",
            "attachments": ["doc-bad-ext"],
        },
    )
    assert bad_res.status_code == 400
    assert bad_res.json()["error"]["code"] == "UNSUPPORTED_ATTACHMENT"

    # Valid attachment retrieved securely & sent
    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    with (
        patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock),
        patch(
            "app.services.cloudinary_storage_service.CloudinaryStorageService.generate_signed_delivery_url",
            return_value=("https://res.cloudinary.com/signed/report.pdf", 1800000000),
        ),
        patch(
            "app.services.attachment_service.AttachmentService._download_bytes_bounded",
            return_value=b"%PDF-1.4\nhello",
        ),
    ):
        ok_res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": ["client@example.com"],
                "subject": "Quarterly Report",
                "body": "<p>Attached report.</p>",
                "body_type": "html",
                "attachments": ["doc-ok"],
            },
        )
    assert ok_res.status_code == 200
    sent_mime = smtp_mock.send_message.call_args.args[0]
    attached_names = [part.get_filename() for part in sent_mime.iter_attachments()]
    assert attached_names == ["report.pdf"]


def test_db_failure_after_provider_send_does_not_falsely_report_success(client: TestClient, mock_db):
    user = _register(client, full_name="Aman", email="aman.dbfail@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp_account(mock_db, workspace_id=user["workspace"]["id"], owner_user_id=user["user"]["id"])

    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    with (
        patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock),
        patch(
            "app.repositories.email_history_repository.EmailHistoryRepository.mark_sent",
            side_effect=PyMongoError("write failed"),
        ),
    ):
        res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": ["client@example.com"],
                "subject": "DB Fail Test",
                "body": "Test body",
                "body_type": "text",
            },
        )
    assert res.status_code == 500
    assert res.json()["error"]["code"] == "DATABASE_PERSISTENCE_WARNING"
    smtp_mock.send_message.assert_called_once()


def test_bulk_send_10000_recipients_from_csv_extract_end_to_end(client: TestClient, mock_db):
    user = _register(client, full_name="Aman Bulk", email="aman.bulk10k@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp_account(mock_db, workspace_id=user["workspace"]["id"], owner_user_id=user["user"]["id"])
    _seed_document(mock_db, doc_id="doc-bulk-1", workspace_id=user["workspace"]["id"], owner_user_id=user["user"]["id"])

    csv_lines = ["Name,Email"] + [f"User {i},lead{i}@example.com" for i in range(10000)]
    csv_bytes = "\n".join(csv_lines).encode("utf-8")

    extract_res = client.post(
        "/api/v1/ai-assistant/recipients/extract",
        headers=headers,
        files={"file": ("leads_10k.csv", csv_bytes, "text/csv")},
    )
    assert extract_res.status_code == 200
    extract_data = extract_res.json()["data"]
    assert extract_data["valid_count"] == 10000
    emails = [item["email"] for item in extract_data["recipients"]]

    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    with (
        patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock) as smtp_cls,
        patch(
            "app.services.cloudinary_storage_service.CloudinaryStorageService.generate_signed_delivery_url",
            return_value=("https://res.cloudinary.com/signed/report.pdf", 1800000000),
        ),
        patch(
            "app.services.attachment_service.AttachmentService._download_bytes_bounded",
            return_value=b"%PDF-1.4\nhello",
        ) as download_mock,
    ):
        bulk_res = client.post(
            "/api/v1/emails/send-bulk",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": [],
                "cc": [],
                "bcc": emails,
                "subject": "10k Outreach",
                "body": "<p>Hello everyone</p>",
                "body_type": "html",
                "attachments": ["doc-bulk-1"],
            },
        )
    assert bulk_res.status_code == 200
    job_id = bulk_res.json()["data"]["job_id"]
    # Attachment fetched only once and SMTP connection opened only once across 1,000 chunks of 10.
    assert download_mock.call_count == 1
    assert smtp_cls.call_count == 1
    assert smtp_mock.send_message.call_count == 1000

    status_res = client.get(f"/api/v1/emails/bulk-status/{job_id}", headers=headers)
    assert status_res.status_code == 200
    job = status_res.json()["data"]
    assert job["total_recipients"] == 10000
    assert job["recipients_sent"] == 10000
    assert job["recipients_failed"] == 0
    assert job["batch_size"] == 10
    assert job["total_batches"] == 1000
    assert job["batches_completed"] == 1000
    assert job["status"] == "completed"


def test_bulk_send_halts_cleanly_on_provider_rate_limit(client: TestClient, mock_db):
    from app.schemas.email_sending import EmailSendingError

    user = _register(client, full_name="Aman Limit", email="aman.limit@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp_account(mock_db, workspace_id=user["workspace"]["id"], owner_user_id=user["user"]["id"])

    recipients = [f"user{i}@example.com" for i in range(150)]
    call_counter = {"count": 0}

    def fake_send(**kwargs):
        call_counter["count"] += 1
        if call_counter["count"] == 1:
            return "msg-batch-1"
        raise EmailSendingError(
            "Provider daily limit exceeded.",
            status_code=429,
            error_code="PROVIDER_RATE_LIMIT",
        )

    with patch("app.services.smtp_sending_service.SMTPSendingService.send_email", side_effect=fake_send):
        bulk_res = client.post(
            "/api/v1/emails/send-bulk",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": [],
                "cc": [],
                "bcc": recipients,
                "subject": "Rate Limit Check",
                "body": "<p>Hello</p>",
                "body_type": "html",
            },
        )
    assert bulk_res.status_code == 200
    job_id = bulk_res.json()["data"]["job_id"]
    status_res = client.get(f"/api/v1/emails/bulk-status/{job_id}", headers=headers)
    assert status_res.status_code == 200
    job = status_res.json()["data"]
    assert job["status"] == "partially_failed"
    assert job["recipients_sent"] == 10
    assert job["recipients_failed"] == 140
    assert len(job["failed_recipients"]) == 140
    assert "Provider daily limit exceeded" in (job["last_error"] or "")


def test_bulk_send_retries_transient_rate_limit_and_completes(client: TestClient, mock_db):
    from app.schemas.email_sending import EmailSendingError

    user = _register(client, full_name="Aman Retry", email="aman.retry@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    _seed_smtp_account(mock_db, workspace_id=user["workspace"]["id"], owner_user_id=user["user"]["id"])

    recipients = [f"retry{i}@example.com" for i in range(15)]
    attempts = {"second_chunk_fails": 0}

    def fake_send(**kwargs):
        to_list = kwargs["payload"].to
        if to_list and to_list[0] == "retry1@example.com" and attempts["second_chunk_fails"] < 2:
            attempts["second_chunk_fails"] += 1
            raise EmailSendingError(
                "Temporary rate limit hit.",
                status_code=429,
                error_code="PROVIDER_RATE_LIMIT",
                retry_after_seconds=1,
            )
        return "msg-ok"

    with patch("app.services.smtp_sending_service.SMTPSendingService.send_email", side_effect=fake_send):
        bulk_res = client.post(
            "/api/v1/emails/send-bulk",
            headers=headers,
            json={
                "email_account_id": "acc-smtp-1",
                "to": recipients,
                "cc": [],
                "bcc": [],
                "subject": "Retry Check",
                "body": "<p>Hello</p>",
                "body_type": "html",
                "send_individually": True,
            },
        )
    assert bulk_res.status_code == 200
    job_id = bulk_res.json()["data"]["job_id"]
    status_res = client.get(f"/api/v1/emails/bulk-status/{job_id}", headers=headers)
    assert status_res.status_code == 200
    job = status_res.json()["data"]
    assert job["status"] == "completed"
    assert job["recipients_sent"] == 15
    assert job["recipients_failed"] == 0
    assert job["failed_recipients"] == []
    assert attempts["second_chunk_fails"] == 2
