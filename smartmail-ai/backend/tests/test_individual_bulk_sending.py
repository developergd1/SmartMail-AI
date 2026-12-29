"""Comprehensive Stage 15-17 tests for Individual Bulk Email Sending System."""

import base64
from datetime import timedelta
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.database import db_manager
from app.core.encryption import encrypt_credential
from app.core.indexes import ensure_indexes
from app.models.collections import (
    CAMPAIGN_DELIVERIES_COLLECTION,
    CAMPAIGN_RECIPIENTS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
    EMAIL_HISTORY_COLLECTION,
    USERS_COLLECTION,
)
from app.models.enums import (
    CampaignErrorCategory,
    CampaignRecipientStatus,
    CampaignSendingMode,
    CampaignStatus,
    DeliveryStatus,
    EmailAccountStatus,
    EmailProvider,
    SmtpEncryptionType,
)
from app.services.bulk_sending_worker import BulkSendingWorker
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"


@pytest.fixture(autouse=True)
def individual_bulk_env(monkeypatch):
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-g-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-g-sec")
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "test-ms-id")
    monkeypatch.setenv("MICROSOFT_CLIENT_SECRET", "test-ms-sec")
    monkeypatch.setenv("CAMPAIGN_WORKER_ENABLED", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client: TestClient, full_name: str, email: str) -> dict:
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


def _seed_smtp(mock_db, *, ws_id: str, uid: str, acc_id: str = "acc-smtp-indiv") -> None:
    now = utc_now()
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": acc_id,
            "workspace_id": ws_id,
            "owner_user_id": uid,
            "provider": str(EmailProvider.SMTP),
            "email_address": "sender@growthindia.test",
            "display_name": "Growth India",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "smtp_host": "smtp.growthindia.test",
            "smtp_port": 587,
            "smtp_encryption": str(SmtpEncryptionType.STARTTLS),
            "smtp_username": "sender@growthindia.test",
            "encrypted_smtp_password": encrypt_credential("pw", workspace_id=ws_id, provider="smtp"),
            "connected_at": now,
            "last_validated_at": now,
            "created_at": now,
            "updated_at": now,
        }
    )


def _seed_oauth(
    mock_db,
    *,
    ws_id: str,
    uid: str,
    acc_id: str,
    provider: EmailProvider,
    email: str,
) -> None:
    now = utc_now()
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": acc_id,
            "workspace_id": ws_id,
            "owner_user_id": uid,
            "provider": str(provider),
            "email_address": email,
            "display_name": f"{provider.upper()} Sender",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "encrypted_access_token": encrypt_credential("tok", workspace_id=ws_id, provider=str(provider)),
            "encrypted_refresh_token": encrypt_credential("ref", workspace_id=ws_id, provider=str(provider)),
            "token_expires_at": now + timedelta(minutes=30),
            "connected_at": now,
            "last_validated_at": now,
            "created_at": now,
            "updated_at": now,
        }
    )


@pytest.mark.parametrize("recipient_count", [1, 10, 100])
def test_individual_delivery_privacy_and_scale(client: TestClient, mock_db, recipient_count: int):
    ensure_indexes(mock_db)
    user = _register(client, "Indiv Tester", f"indiv{recipient_count}@example.com")
    headers = _auth(user["access_token"])
    ws_id, uid = user["workspace"]["id"], user["user"]["id"]
    _seed_oauth(
        mock_db,
        ws_id=ws_id,
        uid=uid,
        acc_id="acc-g-scale",
        provider=EmailProvider.GMAIL,
        email="g.sender@gmail.com",
    )

    csv_rows = ["Name,Email,Company,City"] + [
        f"Person{i},person{i}@example.com,Company{i},City{i}"
        for i in range(recipient_count)
    ]
    up = client.post(
        "/api/v1/campaigns/import",
        headers=headers,
        files={"file": ("list.csv", "\n".join(csv_rows).encode("utf-8"), "text/csv")},
    ).json()["data"]

    camp = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "campaign_name": f"Scale {recipient_count}",
            "sender_account_id": "acc-g-scale",
            "sending_mode": str(CampaignSendingMode.INDIVIDUAL),
            "subject_template": "Application Regarding {{company}}",
            "body_template": "<p>Dear {{name}}, welcome to {{company}} in {{city}}.</p>",
            "body_format": "html",
            "batch_size": 50,
            "rate_per_minute": 120,
        },
    ).json()["data"]
    cid = camp["id"]
    assert camp["sending_mode"] == str(CampaignSendingMode.INDIVIDUAL)

    client.post(
        f"/api/v1/campaigns/{cid}/import-recipients",
        headers=headers,
        json={
            "import_id": up["import_id"],
            "selected_sheets": ["Sheet1"],
            "email_column": "Email",
            "name_column": "Name",
            "company_column": "Company",
        },
    )

    start = client.post(
        f"/api/v1/campaigns/{cid}/send",
        headers=headers,
        json={"confirmed": True, "permission_confirmed": True},
    )
    assert start.status_code == 200

    # Double-click / duplicate send must be rejected
    dup_start = client.post(
        f"/api/v1/campaigns/{cid}/send",
        headers=headers,
        json={"confirmed": True, "permission_confirmed": True},
    )
    assert dup_start.status_code == 400
    assert dup_start.json()["error"]["code"] == "CAMPAIGN_ALREADY_STARTED"

    # Exactly N unique delivery jobs created in campaign_deliveries
    assert mock_db[CAMPAIGN_DELIVERIES_COLLECTION].count_documents({"campaign_id": cid}) == recipient_count

    sent_raws: list[str] = []

    def fake_gmail_post(url, *, headers=None, json=None):
        _ = (url, headers)
        raw_text = base64.urlsafe_b64decode(json["raw"].encode("ascii")).decode("utf-8")
        sent_raws.append(raw_text)
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {"id": f"gm-{len(sent_raws)}"}
        return resp

    worker = BulkSendingWorker(mock_db)
    with patch("app.services.gmail_sending_service.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.post.side_effect = fake_gmail_post
        while True:
            tick = worker.process_campaign_batch(
                workspace_id=ws_id,
                owner_user_id=uid,
                campaign_id=cid,
                max_items=50,
                apply_pacing=False,
            )
            if tick["processed"] == 0:
                break

    assert len(sent_raws) == recipient_count
    all_emails = {f"person{i}@example.com" for i in range(recipient_count)}
    for idx, raw_msg in enumerate(sent_raws):
        expected_email = f"person{idx}@example.com"
        assert f"To: {expected_email}" in raw_msg
        assert "Cc:" not in raw_msg
        assert "Bcc:" not in raw_msg
        assert "List-Unsubscribe:" in raw_msg
        assert f"Dear Person{idx}, welcome to Company{idx} in City{idx}." in raw_msg
        # Privacy check: no other recipient email or personalized company appears
        for other in all_emails - {expected_email}:
            assert other not in raw_msg

    # Verify independent history records and source filtering
    hist_camp = client.get(
        f"/api/v1/email-history?source=campaign&campaign_id={cid}&limit=50",
        headers=headers,
    ).json()["data"]
    assert hist_camp["total"] == recipient_count
    hist_compose = client.get(
        "/api/v1/email-history?source=compose&limit=50",
        headers=headers,
    ).json()["data"]
    assert hist_compose["total"] == 0


def test_outlook_smtp_personalization_escaping_and_missing_values(client: TestClient, mock_db):
    user = _register(client, "Multi Provider", "multiprov@example.com")
    headers = _auth(user["access_token"])
    ws_id, uid = user["workspace"]["id"], user["user"]["id"]
    _seed_oauth(
        mock_db,
        ws_id=ws_id,
        uid=uid,
        acc_id="acc-out-indiv",
        provider=EmailProvider.OUTLOOK,
        email="out@outlook.com",
    )
    _seed_smtp(mock_db, ws_id=ws_id, uid=uid, acc_id="acc-smtp-indiv")

    csv_rows = "\n".join(
        [
            "Name,Email,Company,Role",
            "<script>alert(1)</script>Rahul,rahul@example.com,<b>Acme</b>,Engineer",
            ",noname@example.com,,",
        ]
    ).encode("utf-8")
    up = client.post(
        "/api/v1/campaigns/import",
        headers=headers,
        files={"file": ("xss.csv", csv_rows, "text/csv")},
    ).json()["data"]

    # Outlook individual send
    camp_out = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "campaign_name": "Outlook Indiv",
            "sender_account_id": "acc-out-indiv",
            "sending_mode": "individual",
            "subject_template": 'Role at {{company | default: "our team"}}',
            "body_template": '<p>Hi {{name | default: "Friend"}}, Role: {{role | default: "Member"}}</p>',
            "body_format": "html",
        },
    ).json()["data"]["id"]
    client.post(
        f"/api/v1/campaigns/{camp_out}/import-recipients",
        headers=headers,
        json={"import_id": up["import_id"], "selected_sheets": ["Sheet1"], "email_column": "Email", "name_column": "Name", "company_column": "Company"},
    )
    client.post(f"/api/v1/campaigns/{camp_out}/send", headers=headers, json={"confirmed": True, "permission_confirmed": True})

    graph_payloads: list[dict] = []

    def fake_outlook_post(url, *, headers=None, json=None):
        _ = (url, headers)
        graph_payloads.append(json["message"])
        resp = MagicMock()
        resp.status_code = 202
        resp.headers = {"request-id": f"out-req-{len(graph_payloads)}"}
        return resp

    worker = BulkSendingWorker(mock_db)
    with patch("app.services.outlook_sending_service.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.post.side_effect = fake_outlook_post
        out = worker.process_campaign_batch(workspace_id=ws_id, owner_user_id=uid, campaign_id=camp_out, apply_pacing=False)
        assert out["counts"]["sent_count"] == 2

    assert len(graph_payloads) == 2
    assert graph_payloads[0]["toRecipients"] == [{"emailAddress": {"address": "rahul@example.com"}}]
    assert graph_payloads[0]["ccRecipients"] == []
    assert graph_payloads[0]["bccRecipients"] == []
    assert "<script>" not in graph_payloads[0]["body"]["content"]
    assert "&lt;script&gt;" in graph_payloads[0]["body"]["content"]
    assert graph_payloads[1]["toRecipients"] == [{"emailAddress": {"address": "noname@example.com"}}]
    assert graph_payloads[1]["subject"] == "Role at our team"
    assert "Hi Friend, Role: Member" in graph_payloads[1]["body"]["content"]

    # SMTP individual send privacy check
    camp_smtp = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "campaign_name": "SMTP Indiv",
            "sender_account_id": "acc-smtp-indiv",
            "sending_mode": "individual",
            "subject_template": "Hi {{name}}",
            "body_template": "Hello {{name}}",
            "body_format": "text",
        },
    ).json()["data"]["id"]
    client.post(f"/api/v1/campaigns/{camp_smtp}/recipients", headers=headers, json={"email": "s1@example.com", "name": "S1"})
    client.post(f"/api/v1/campaigns/{camp_smtp}/recipients", headers=headers, json={"email": "s2@example.com", "name": "S2"})
    client.post(f"/api/v1/campaigns/{camp_smtp}/send", headers=headers, json={"confirmed": True, "permission_confirmed": True})

    smtp_mock = MagicMock()
    smtp_mock.send_message.return_value = {}
    with patch("app.services.smtp_sending_service.smtplib.SMTP", return_value=smtp_mock):
        out_smtp = worker.process_campaign_batch(workspace_id=ws_id, owner_user_id=uid, campaign_id=camp_smtp, apply_pacing=False)
        assert out_smtp["counts"]["sent_count"] == 2
    assert smtp_mock.send_message.call_count == 2
    first_call_to_addrs = smtp_mock.send_message.call_args_list[0].kwargs["to_addrs"]
    second_call_to_addrs = smtp_mock.send_message.call_args_list[1].kwargs["to_addrs"]
    assert first_call_to_addrs == ["s1@example.com"]
    assert second_call_to_addrs == ["s2@example.com"]


def test_retry_after_idempotency_worker_restart_and_single_recipient_retry(client: TestClient, mock_db):
    user = _register(client, "Retry Tester", "retry@example.com")
    other = _register(client, "Other Workspace", "other.ws@example.com")
    hdr_a, hdr_b = _auth(user["access_token"]), _auth(other["access_token"])
    ws_id, uid = user["workspace"]["id"], user["user"]["id"]
    _seed_oauth(
        mock_db,
        ws_id=ws_id,
        uid=uid,
        acc_id="acc-g-retry",
        provider=EmailProvider.GMAIL,
        email="g.retry@gmail.com",
    )

    camp_id = client.post(
        "/api/v1/campaigns",
        headers=hdr_a,
        json={
            "campaign_name": "Resilience Run",
            "sender_account_id": "acc-g-retry",
            "sending_mode": "individual",
            "subject_template": "Test {{name}}",
            "body_template": "<p>Body {{name}}</p>",
            "body_format": "html",
        },
    ).json()["data"]["id"]
    r1 = client.post(f"/api/v1/campaigns/{camp_id}/recipients", headers=hdr_a, json={"email": "r1@example.com", "name": "R1"}).json()["id"]
    r2 = client.post(f"/api/v1/campaigns/{camp_id}/recipients", headers=hdr_a, json={"email": "r2@example.com", "name": "R2"}).json()["id"]
    r3 = client.post(f"/api/v1/campaigns/{camp_id}/recipients", headers=hdr_a, json={"email": "r3@example.com", "name": "R3"}).json()["id"]
    client.post(f"/api/v1/campaigns/{camp_id}/send", headers=hdr_a, json={"confirmed": True, "permission_confirmed": True})

    # Simulate: r1 succeeds, r2 hits 429 with Retry-After: 90 (triggers pause), r3 stays QUEUED
    calls = {"n": 0}

    def fake_post(url, *, headers=None, json=None):
        _ = (url, headers, json)
        calls["n"] += 1
        resp = MagicMock()
        if calls["n"] == 1:
            resp.status_code = 200
            resp.json.return_value = {"id": "gm-r1-ok"}
            return resp
        resp.status_code = 429
        resp.headers = {"Retry-After": "90"}
        resp.json.return_value = {"error": {"errors": [{"reason": "rateLimitExceeded"}]}}
        return resp

    worker = BulkSendingWorker(mock_db)
    with patch("app.services.gmail_sending_service.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.post.side_effect = fake_post
        tick1 = worker.process_campaign_batch(workspace_id=ws_id, owner_user_id=uid, campaign_id=camp_id, apply_pacing=False)
        assert tick1["status"] == str(CampaignStatus.PAUSED)

    # Simulate worker crash while r3 was PROCESSING, then resume -> r1 must NEVER be resent!
    mock_db[CAMPAIGN_RECIPIENTS_COLLECTION].update_one(
        {"_id": r3},
        {"$set": {"status": str(CampaignRecipientStatus.PROCESSING)}},
    )
    assert client.post(f"/api/v1/campaigns/{camp_id}/resume", headers=hdr_a).status_code == 200
    mock_db[CAMPAIGN_RECIPIENTS_COLLECTION].update_one({"_id": r2}, {"$set": {"next_retry_at": None}})

    # Now r2 times out (ambiguous NETWORK_TIMEOUT -> FAILED, no auto-retry), r3 succeeds
    def fake_post_timeout_then_ok(url, *, headers=None, json=None):
        _ = (url, headers)
        raw_text = base64.urlsafe_b64decode(json["raw"].encode("ascii")).decode("utf-8")
        if "r2@example.com" in raw_text:
            import httpx
            raise httpx.ReadTimeout("timeout")
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {"id": "gm-r3-ok"}
        return resp

    with patch("app.services.gmail_sending_service.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.post.side_effect = fake_post_timeout_then_ok
        tick2 = worker.process_campaign_batch(workspace_id=ws_id, owner_user_id=uid, campaign_id=camp_id, apply_pacing=False)
        assert tick2["counts"]["sent_count"] == 2
        assert tick2["counts"]["failed_count"] == 1

    r2_doc = mock_db[CAMPAIGN_RECIPIENTS_COLLECTION].find_one({"_id": r2})
    assert r2_doc["error_category"] == str(CampaignErrorCategory.NETWORK_ERROR)
    assert r2_doc["delivery_status"] == str(DeliveryStatus.UNKNOWN)

    # Cross-workspace retry must be blocked (404)
    assert client.post(f"/api/v1/campaigns/{camp_id}/recipients/{r2}/retry", headers=hdr_b).status_code == 404

    # Single-recipient retry requeues only r2 and succeeds without resending r1 or r3 or duplicating email_history!
    assert client.post(f"/api/v1/campaigns/{camp_id}/recipients/{r2}/retry", headers=hdr_a).status_code == 200
    sent_after_retry: list[str] = []

    def fake_ok_final(url, *, headers=None, json=None):
        _ = (url, headers)
        raw_text = base64.urlsafe_b64decode(json["raw"].encode("ascii")).decode("utf-8")
        sent_after_retry.append(raw_text)
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {"id": "gm-r2-retried"}
        return resp

    with patch("app.services.gmail_sending_service.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.post.side_effect = fake_ok_final
        tick3 = worker.process_campaign_batch(workspace_id=ws_id, owner_user_id=uid, campaign_id=camp_id, apply_pacing=False)
        assert tick3["counts"]["sent_count"] == 3
        assert tick3["counts"]["failed_count"] == 0

    assert len(sent_after_retry) == 1
    assert "To: r2@example.com" in sent_after_retry[0]
    assert mock_db[EMAIL_HISTORY_COLLECTION].count_documents({"campaign_id": camp_id}) == 3
    assert mock_db[CAMPAIGN_DELIVERIES_COLLECTION].find_one({"_id": f"{camp_id}:{r2}"})["provider_message_id"] == "gm-r2-retried"
