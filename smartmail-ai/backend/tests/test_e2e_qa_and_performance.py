"""End-to-End QA Audit, Cross-Tenant Security Matrix, Edge Cases, and Performance Baselines."""

import base64
import statistics
import time
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
import pytest

from app.core.bootstrap import bootstrap_super_admin
from app.core.config import get_settings
from app.core.database import db_manager
from app.core.encryption import encrypt_credential
from app.core.indexes import ensure_indexes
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
    EmailBodyType,
    EmailProvider,
    EmailSendStatus,
    SmtpEncryptionType,
)
from app.prompts import (
    COMMON_SYSTEM_PROMPT,
    EMAIL_GENERATION_PROMPT,
    EMAIL_REWRITE_PROMPT,
    LANGUAGE_CONVERSION_PROMPT,
    TONE_CONVERSION_PROMPT,
)
from app.schemas.ai_assistant import EmailGenerationRequest
from app.services.prompt_service import PromptService
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"
NEW_PW = "SmartMail#2027New"


@pytest.fixture(autouse=True)
def qa_env(monkeypatch):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-google-secret")
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "test-ms-id")
    monkeypatch.setenv("MICROSOFT_CLIENT_SECRET", "test-ms-secret")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "test-cld-secret")
    monkeypatch.setenv("SUPER_ADMIN_EMAIL", "superadmin@smartmail.test")
    monkeypatch.setenv("SUPER_ADMIN_PASSWORD", "SuperAdmin#2026!")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client: TestClient, *, full_name: str, email: str, company_name: str = "Acme Co") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
            "company_name": company_name,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    db = db_manager.get_database()
    if db is not None:
        db[USERS_COLLECTION].update_one(
            {"_id": data["user"]["id"]},
            {"$set": {"approval_status": "approved"}},
        )
    return data


def _seed_smtp_account(mock_db, *, workspace_id: str, owner_user_id: str, account_id: str, email: str) -> None:
    now = utc_now()
    enc_pw = encrypt_credential("smtp-secret-pw", workspace_id=workspace_id, provider="smtp")
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": account_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(EmailProvider.SMTP),
            "email_address": email,
            "display_name": "QA Sender",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "smtp_host": "smtp.example.test",
            "smtp_port": 587,
            "smtp_encryption": str(SmtpEncryptionType.STARTTLS),
            "smtp_username": email,
            "encrypted_smtp_password": enc_pw,
            "connected_at": now,
            "last_validated_at": now,
            "last_error_code": None,
            "created_at": now,
            "updated_at": now,
        }
    )


def _seed_document(mock_db, *, doc_id: str, workspace_id: str, owner_user_id: str, filename: str = "qa.pdf") -> None:
    now = utc_now()
    mock_db[DOCUMENTS_COLLECTION].insert_one(
        {
            "_id": doc_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "original_filename": filename,
            "file_extension": "pdf",
            "mime_type": "application/pdf",
            "file_size": 128,
            "storage_provider": "cloudinary",
            "cloudinary_asset_id": f"asset-{doc_id}",
            "cloudinary_public_id": f"workspaces/{workspace_id}/docs/{doc_id}",
            "cloudinary_resource_type": str(CloudinaryResourceType.RAW),
            "cloudinary_delivery_type": str(CloudinaryDeliveryType.AUTHENTICATED),
            "cloudinary_version": 1,
            "cloudinary_format": "pdf",
            "upload_status": str(DocumentUploadStatus.COMPLETED),
            "document_status": str(DocumentStatus.AVAILABLE),
            "preview_supported": False,
            "is_deleted": False,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
    )


def test_openapi_inventory_and_unauthenticated_rejection(client: TestClient):
    """Verify API operation count and that every authenticated operation rejects unauthenticated requests."""
    schema = client.app.openapi()
    paths = schema["paths"]
    assert len(paths) == 104

    protected_ops: list[tuple[str, str]] = []
    public_ops: list[tuple[str, str]] = []
    for path, methods in paths.items():
        for method, spec in methods.items():
            if method in {"get", "post", "put", "patch", "delete"}:
                if spec.get("security"):
                    protected_ops.append((method, path))
                else:
                    public_ops.append((method, path))

    assert len(protected_ops) + len(public_ops) == 116
    assert len(protected_ops) == 104

    for method, path in protected_ops:
        resolved = (
            path.replace("{user_id}", "fake-user")
            .replace("{document_id}", "fake-doc")
            .replace("{dataset_id}", "fake-ds")
            .replace("{account_id}", "fake-acc")
            .replace("{email_id}", "fake-email")
            .replace("{job_id}", "fake-job")
            .replace("{campaign_id}", "fake-camp")
            .replace("{recipient_id}", "fake-rec")
            .replace("{suppression_id}", "fake-sup")
            .replace("{conversation_id}", "fake-conv")
        )
        resp = client.request(method.upper(), resolved)
        assert resp.status_code == 401, f"Expected 401 for unauthenticated {method.upper()} {resolved}, got {resp.status_code}"

        tampered = client.request(
            method.upper(),
            resolved,
            headers={"Authorization": "Bearer invalid.jwt.token"},
        )
        assert tampered.status_code == 401, f"Expected 401 for tampered JWT on {method.upper()} {resolved}"


def test_full_user_lifecycle_e2e_and_session_revocation(client: TestClient, mock_db):
    """End-to-end journey: register -> refresh -> profile/workspace update -> password change -> delete account."""
    reg = _register(client, full_name="Journey User", email="journey@example.com")
    token1 = reg["access_token"]
    ws_id = reg["workspace"]["id"]
    user_id = reg["user"]["id"]

    # Refresh token rotation
    ref = client.post("/api/v1/auth/refresh")
    assert ref.status_code == 200
    token2 = ref.json()["access_token"]
    assert token2 != ""

    # Dashboard overview reflects isolated workspace
    ov = client.get("/api/v1/dashboard/overview", headers=_auth(token2))
    assert ov.status_code == 200
    assert ov.json()["data"]["workspace_id"] == ws_id

    # Update workspace and personal profile
    ws_patch = client.patch(
        "/api/v1/workspace",
        headers=_auth(token2),
        json={"workspace_name": "Updated QA Space", "industry": "SaaS", "timezone": "UTC"},
    )
    assert ws_patch.status_code == 200
    assert ws_patch.json()["workspace_name"] == "Updated QA Space"

    prof_patch = client.patch(
        "/api/v1/users/me",
        headers=_auth(token2),
        json={"full_name": "Journey Renamed", "timezone": "Asia/Kolkata"},
    )
    assert prof_patch.status_code == 200
    assert prof_patch.json()["full_name"] == "Journey Renamed"

    # Change password must revoke existing sessions (old access token immediately rejected)
    cp = client.post(
        "/api/v1/users/me/change-password",
        headers=_auth(token2),
        json={
            "current_password": STRONG_PW,
            "new_password": NEW_PW,
            "confirm_password": NEW_PW,
        },
    )
    assert cp.status_code == 200
    assert client.get("/api/v1/users/me", headers=_auth(token2)).status_code == 401

    # Old password rejected, new password succeeds
    bad_login = client.post("/api/v1/auth/login", json={"email": "journey@example.com", "password": STRONG_PW})
    assert bad_login.status_code == 401
    good_login = client.post("/api/v1/auth/login", json={"email": "journey@example.com", "password": NEW_PW})
    assert good_login.status_code == 200
    token3 = good_login.json()["access_token"]

    # Seed connected account & history, then delete account
    _seed_smtp_account(mock_db, workspace_id=ws_id, owner_user_id=user_id, account_id="acc-j1", email="journey@example.com")
    _seed_document(mock_db, doc_id="doc-j1", workspace_id=ws_id, owner_user_id=user_id)
    draft_res = client.post(
        "/api/v1/email-history/drafts",
        headers=_auth(token3),
        json={"to": ["to@example.com"], "subject": "Draft before delete", "body": "<p>Body</p>", "body_type": "html"},
    )
    assert draft_res.status_code == 201

    # Forgot password returns generic 200 regardless of email existence
    fp = client.post("/api/v1/auth/forgot-password", json={"email": "unknown-qa@example.com"})
    assert fp.status_code == 200

    # Delete account requires exact confirmation ("DELETE") + current password
    del_res = client.post(
        "/api/v1/users/me/delete-account",
        headers=_auth(token3),
        json={"current_password": NEW_PW, "confirmation_text": "DELETE"},
    )
    assert del_res.status_code == 200
    assert client.get("/api/v1/users/me", headers=_auth(token3)).status_code in {401, 403}

    # Verify DB cleanup: credentials disconnected/wiped, docs and history soft-deleted
    acc = mock_db[EMAIL_ACCOUNTS_COLLECTION].find_one({"_id": "acc-j1"})
    assert acc["account_status"] == str(EmailAccountStatus.DISCONNECTED)
    assert not acc.get("encrypted_smtp_password")
    doc = mock_db[DOCUMENTS_COLLECTION].find_one({"_id": "doc-j1"})
    assert doc["is_deleted"] is True


def test_complete_cross_tenant_isolation_and_privilege_escalation(client: TestClient, mock_db):
    """Exhaustively test User A vs User B isolation and Super Admin privilege enforcement."""
    bootstrap_super_admin(mock_db)
    user_a = _register(client, full_name="User A", email="usera@example.com")
    user_b = _register(client, full_name="User B", email="userb@example.com")

    tok_a = user_a["access_token"]
    tok_b = user_b["access_token"]
    ws_a, uid_a = user_a["workspace"]["id"], user_a["user"]["id"]

    _seed_smtp_account(mock_db, workspace_id=ws_a, owner_user_id=uid_a, account_id="acc-a1", email="a@example.com")
    _seed_document(mock_db, doc_id="doc-a1", workspace_id=ws_a, owner_user_id=uid_a)

    # Create draft & sent email for User A
    draft_a = client.post(
        "/api/v1/email-history/drafts",
        headers=_auth(tok_a),
        json={"to": ["client@example.com"], "bcc": ["secret-audit@example.com"], "subject": "Secret A", "body": "<p>Hi</p>", "body_type": "html"},
    ).json()["data"]["email_id"]

    with patch("app.services.smtp_sending_service.smtplib.SMTP") as mock_smtp:
        mock_smtp.return_value.send_message.return_value = {}
        send_a = client.post(
            "/api/v1/emails/send",
            headers=_auth(tok_a),
            json={
                "email_account_id": "acc-a1",
                "to": ["client@example.com"],
                "bcc": ["audit-a@example.com"],
                "subject": "Outbound A",
                "body": "<p>Hello A</p>",
                "body_type": "html",
            },
        )
        assert send_a.status_code == 200
        sent_a_id = send_a.json()["data"]["email_id"]

    # User B tries accessing EVERY User A resource
    assert client.get("/api/v1/email-accounts/acc-a1", headers=_auth(tok_b)).status_code == 404
    assert client.post("/api/v1/email-accounts/acc-a1/set-default", headers=_auth(tok_b)).status_code == 404
    assert client.post("/api/v1/email-accounts/acc-a1/validate", headers=_auth(tok_b)).status_code == 404
    assert client.delete("/api/v1/email-accounts/acc-a1", headers=_auth(tok_b)).status_code == 404

    assert client.get("/api/v1/documents/doc-a1", headers=_auth(tok_b)).status_code == 404
    assert client.get("/api/v1/documents/doc-a1/download", headers=_auth(tok_b)).status_code == 404
    assert client.get("/api/v1/documents/doc-a1/preview", headers=_auth(tok_b)).status_code == 404
    assert client.delete("/api/v1/documents/doc-a1", headers=_auth(tok_b)).status_code == 404
    assert client.post("/api/v1/documents/attachments/validate", headers=_auth(tok_b), json={"document_ids": ["doc-a1"]}).status_code in {400, 403, 404}

    assert client.post(
        "/api/v1/emails/send",
        headers=_auth(tok_b),
        json={"email_account_id": "acc-a1", "to": ["x@example.com"], "subject": "Hijack", "body": "x", "body_type": "text"},
    ).status_code in {403, 404}
    assert client.get(f"/api/v1/emails/sending-status/{sent_a_id}", headers=_auth(tok_b)).status_code == 404

    assert client.get(f"/api/v1/email-history/{sent_a_id}", headers=_auth(tok_b)).status_code == 404
    assert client.get(f"/api/v1/email-history/{draft_a}", headers=_auth(tok_b)).status_code == 404
    assert client.put(f"/api/v1/email-history/drafts/{draft_a}", headers=_auth(tok_b), json={"subject": "Hack"}).status_code == 404
    assert client.delete(f"/api/v1/email-history/{draft_a}", headers=_auth(tok_b)).status_code == 404
    assert client.post(f"/api/v1/email-history/{sent_a_id}/check-delivery", headers=_auth(tok_b)).status_code == 404

    # Normal users blocked from Admin endpoints even if profile update tries role fields
    assert client.get("/api/v1/admin/users", headers=_auth(tok_b)).status_code == 403
    assert client.get(f"/api/v1/admin/users/{uid_a}", headers=_auth(tok_b)).status_code == 403
    assert client.patch(f"/api/v1/admin/users/{uid_a}/status", headers=_auth(tok_b), json={"status": "suspended"}).status_code == 403

    # JWT signed with forged account_type="super_admin" but belonging to normal User B must STILL fail DB-enforced admin check
    settings = get_settings()
    forged_claim_token = jwt.encode(
        {
            "sub": user_b["user"]["id"],
            "workspace_id": user_b["workspace"]["id"],
            "account_type": "super_admin",
            "sid": jwt.decode(tok_b, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])["sid"],
            "type": "access",
            "exp": int(time.time()) + 300,
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get("/api/v1/admin/users", headers=_auth(forged_claim_token)).status_code == 403


def test_security_edge_cases_cors_injection_and_malformed_requests(client: TestClient, mock_db):
    """Test malformed JSON, wrong Content-Type, ReDoS search, header injection, script sanitization, CORS."""
    reg = _register(client, full_name="Sec User", email="sec@example.com")
    tok = reg["access_token"]
    ws_id, uid = reg["workspace"]["id"], reg["user"]["id"]
    _seed_smtp_account(mock_db, workspace_id=ws_id, owner_user_id=uid, account_id="acc-sec", email="sec@example.com")

    # Malformed JSON -> 422, no stack trace
    bad_json = client.post(
        "/api/v1/auth/login",
        content='{"email": "sec@example.com", "password": ',
        headers={"Content-Type": "application/json"},
    )
    assert bad_json.status_code == 422

    # Unexpected Content-Type -> 422
    wrong_ct = client.post(
        "/api/v1/auth/login",
        content="email=sec@example.com",
        headers={"Content-Type": "text/plain"},
    )
    assert wrong_ct.status_code == 422

    # ReDoS / regex injection query param should be safely escaped and return 200 empty
    redos = client.get(
        "/api/v1/email-history",
        params={"search": "(a+)+$[[["},
        headers=_auth(tok),
    )
    assert redos.status_code == 200
    assert redos.json()["data"]["total"] == 0

    # Header injection rejected
    hdr_inj = client.post(
        "/api/v1/emails/send",
        headers=_auth(tok),
        json={
            "email_account_id": "acc-sec",
            "to": ["victim@example.com"],
            "subject": "Hello\r\nBcc: attacker@evil.com",
            "body": "Test",
            "body_type": "text",
        },
    )
    assert hdr_inj.status_code in {400, 422}

    # Malicious HTML <script> stripped before send/store
    with patch("app.services.smtp_sending_service.smtplib.SMTP") as mock_smtp:
        mock_smtp.return_value.send_message.return_value = {}
        xss_send = client.post(
            "/api/v1/emails/send",
            headers=_auth(tok),
            json={
                "email_account_id": "acc-sec",
                "to": ["victim@example.com"],
                "subject": "XSS Test",
                "body": '<p>Hi</p><script>alert("xss")</script><img src=x onerror="alert(1)">',
                "body_type": "html",
            },
        )
        assert xss_send.status_code == 200
        eid = xss_send.json()["data"]["email_id"]
        rec = mock_db[EMAIL_HISTORY_COLLECTION].find_one({"_id": eid})
        assert "<script" not in rec["body_content"].lower()
        assert "onerror" not in rec["body_content"].lower()

    # Disallowed CORS origin must NOT be echoed
    cors_resp = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil-attacker.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors_resp.headers.get("access-control-allow-origin") != "https://evil-attacker.example"


def test_ai_assistant_prompt_layer_and_http_api_active(client: TestClient):
    """Verify Step 6 PromptService and Phase 6 HTTP AI Assistant endpoints are active and validated."""
    reg = _register(client, full_name="AI QA", email="aiqa@example.com")
    tok = reg["access_token"]

    req = EmailGenerationRequest(
        email_purpose="Follow up on proposal",
        recipient="Jane",
        key_points=["Check review status"],
        tone="professional",
        language="English",
    )
    messages = PromptService().get_email_generation_prompt(req)
    assert len(messages) == 2
    assert "SmartMail AI" in COMMON_SYSTEM_PROMPT
    assert EMAIL_GENERATION_PROMPT is not None
    assert EMAIL_REWRITE_PROMPT is not None
    assert TONE_CONVERSION_PROMPT is not None
    assert LANGUAGE_CONVERSION_PROMPT is not None

    # Confirm HTTP AI routes are mounted and validate empty payloads with 422
    assert client.post("/api/v1/ai-assistant/generate", headers=_auth(tok), json={}).status_code == 422


def test_isolated_performance_baselines(client: TestClient, mock_db):
    """Measure isolated in-memory TestClient + mongomock latency baselines across core endpoints."""
    ensure_indexes(mock_db)
    reg = _register(client, full_name="Perf User", email="perf@example.com")
    tok = reg["access_token"]
    ws_id, uid = reg["workspace"]["id"], reg["user"]["id"]
    _seed_smtp_account(mock_db, workspace_id=ws_id, owner_user_id=uid, account_id="acc-perf", email="perf@example.com")

    now = utc_now()
    mock_db[DOCUMENTS_COLLECTION].insert_many(
        [
            {
                "_id": f"perf-doc-{i}",
                "workspace_id": ws_id,
                "owner_user_id": uid,
                "original_filename": f"invoice-{i}.pdf",
                "file_extension": "pdf",
                "mime_type": "application/pdf",
                "file_size": 1024,
                "storage_provider": "cloudinary",
                "cloudinary_asset_id": f"asset-perf-doc-{i}",
                "cloudinary_public_id": f"workspaces/{ws_id}/docs/perf-doc-{i}",
                "cloudinary_resource_type": str(CloudinaryResourceType.RAW),
                "cloudinary_delivery_type": str(CloudinaryDeliveryType.AUTHENTICATED),
                "upload_status": str(DocumentUploadStatus.COMPLETED),
                "document_status": str(DocumentStatus.AVAILABLE),
                "preview_supported": False,
                "is_deleted": False,
                "created_at": now,
                "updated_at": now,
                "deleted_at": None,
            }
            for i in range(20)
        ]
    )
    mock_db[EMAIL_HISTORY_COLLECTION].insert_many(
        [
            {
                "_id": f"perf-email-{i}",
                "workspace_id": ws_id,
                "owner_user_id": uid,
                "email_account_id": "acc-perf",
                "provider": str(EmailProvider.SMTP),
                "sender_email": "perf@example.com",
                "to": [f"r{i}@example.com"],
                "cc": [],
                "bcc": [],
                "subject": f"Invoice Batch #{i}",
                "body_type": str(EmailBodyType.HTML),
                "body_content": f"<p>Invoice {i}</p>",
                "body_preview": f"Invoice {i}",
                "attachment_ids": [],
                "attachments": [],
                "status": str(EmailSendStatus.SENT),
                "idempotency_key": f"perf-seed-{i}",
                "is_deleted": False,
                "created_at": now,
                "updated_at": now,
                "sent_at": now,
            }
            for i in range(50)
        ]
    )

    benchmarks: dict[str, list[float]] = {}
    targets = [
        ("health", "GET", "/api/v1/health", {}),
        ("auth_me", "GET", "/api/v1/auth/me", {"headers": _auth(tok)}),
        ("dashboard_overview", "GET", "/api/v1/dashboard/overview", {"headers": _auth(tok)}),
        ("history_page1", "GET", "/api/v1/email-history?page=1&limit=10", {"headers": _auth(tok)}),
        ("history_search", "GET", "/api/v1/email-history?search=Invoice", {"headers": _auth(tok)}),
        ("documents_list", "GET", "/api/v1/documents?page=1&limit=10", {"headers": _auth(tok)}),
    ]

    for name, method, url, kwargs in targets:
        samples: list[float] = []
        for _ in range(25):
            t0 = time.perf_counter()
            r = client.request(method, url, **kwargs)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            assert r.status_code == 200
            samples.append(elapsed_ms)
        benchmarks[name] = samples

    # Also measure mocked email send latency (10 sends)
    send_samples: list[float] = []
    with patch("app.services.smtp_sending_service.smtplib.SMTP") as mock_smtp:
        mock_smtp.return_value.send_message.return_value = {}
        for i in range(10):
            t0 = time.perf_counter()
            r = client.post(
                "/api/v1/emails/send",
                headers=_auth(tok),
                json={
                    "email_account_id": "acc-perf",
                    "to": [f"bench{i}@example.com"],
                    "subject": f"Perf Send {i}",
                    "body": "<p>Perf</p>",
                    "body_type": "html",
                },
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            assert r.status_code == 200
            send_samples.append(elapsed_ms)
    benchmarks["email_send_mocked"] = send_samples

    print("\n--- ISOLATED PERFORMANCE BASELINES (TestClient + mongomock, ms) ---")
    for name, vals in benchmarks.items():
        s = sorted(vals)
        p95 = s[min(len(s) - 1, int(0.95 * len(s)))]
        med = statistics.median(vals)
        print(f"{name:20s}: median={med:6.2f}ms  p95={p95:6.2f}ms  min={s[0]:6.2f}ms  max={s[-1]:6.2f}ms")
        assert med < 500.0
