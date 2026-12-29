"""Comprehensive tests for SmartMail AI Bulk Email Campaign Manager (Stages 2–17)."""

import base64
import io
import json
import time
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.database import db_manager
from app.core.encryption import encrypt_credential
from app.core.indexes import ensure_indexes
from app.models.collections import (
    CAMPAIGN_JOBS_COLLECTION,
    CAMPAIGN_RECIPIENTS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
    EMAIL_CAMPAIGNS_COLLECTION,
    EMAIL_HISTORY_COLLECTION,
    USERS_COLLECTION,
)
from app.models.enums import (
    CampaignErrorCategory,
    CampaignRecipientStatus,
    CampaignStatus,
    EmailAccountStatus,
    EmailProvider,
    SmtpEncryptionType,
)
from app.schemas.email_sending import EmailSendingError
from app.services.bulk_sending_worker import BulkSendingWorker
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"


@pytest.fixture(autouse=True)
def bulk_env(monkeypatch):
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


def _seed_smtp_account(mock_db, *, workspace_id: str, owner_user_id: str, account_id: str = "acc-smtp-bulk") -> None:
    now = utc_now()
    enc_pw = encrypt_credential("smtp-pw", workspace_id=workspace_id, provider="smtp")
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": account_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(EmailProvider.SMTP),
            "email_address": "bulk.sender@example.com",
            "display_name": "Bulk Sender",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "smtp_host": "smtp.example.test",
            "smtp_port": 587,
            "smtp_encryption": str(SmtpEncryptionType.STARTTLS),
            "smtp_username": "bulk.sender@example.com",
            "encrypted_smtp_password": enc_pw,
            "connected_at": now,
            "last_validated_at": now,
            "created_at": now,
            "updated_at": now,
        }
    )


def _seed_oauth_account(
    mock_db,
    *,
    workspace_id: str,
    owner_user_id: str,
    account_id: str,
    provider: EmailProvider,
    email: str,
) -> None:
    now = utc_now()
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": account_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "provider": str(provider),
            "email_address": email,
            "display_name": f"{provider.upper()} Account",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "encrypted_access_token": encrypt_credential("tok", workspace_id=workspace_id, provider=str(provider)),
            "encrypted_refresh_token": encrypt_credential("ref", workspace_id=workspace_id, provider=str(provider)),
            "token_expires_at": now,
            "connected_at": now,
            "last_validated_at": now,
            "created_at": now,
            "updated_at": now,
        }
    )


def _build_multisheet_xlsx(sheets: dict[str, list[list[str]]]) -> bytes:
    """Construct a valid multi-sheet OOXML .xlsx file without requiring openpyxl."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            + "".join(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in range(1, len(sheets) + 1)
            )
            + "</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        sheet_tags = []
        rel_tags = []
        for idx, (sheet_name, rows) in enumerate(sheets.items(), start=1):
            sheet_tags.append(f'<sheet name="{sheet_name}" sheetId="{idx}" r:id="rId{idx}"/>')
            rel_tags.append(
                f'<Relationship Id="rId{idx}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{idx}.xml"/>'
            )
            row_xml = []
            for r_idx, row in enumerate(rows, start=1):
                cells_xml = []
                for c_idx, val in enumerate(row):
                    col_letter = chr(ord("A") + c_idx)
                    escaped = (
                        str(val)
                        .replace("&", "&amp;")
                        .replace("<", "&lt;")
                        .replace(">", "&gt;")
                    )
                    cells_xml.append(f'<c r="{col_letter}{r_idx}" t="inlineStr"><is><t>{escaped}</t></is></c>')
                row_xml.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')
            zf.writestr(
                f"xl/worksheets/sheet{idx}.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(row_xml)}</sheetData>'
                "</worksheet>",
            )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{"".join(sheet_tags)}</sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(rel_tags)
            + "</Relationships>",
        )
    return buf.getvalue()


def test_spreadsheet_parsing_xlsx_xls_csv_and_invalid_rejections(client: TestClient):
    user = _register(client, "Sheet Tester", "sheet@example.com")
    headers = _auth(user["access_token"])

    # 1. Valid multi-sheet XLSX with variant email header ("Contact Email")
    xlsx_bytes = _build_multisheet_xlsx(
        {
            "Leads": [
                ["Full Name", "Contact Email", "Company Name", "City"],
                ["Rahul Sharma", "rahul@abc.com", "ABC Ltd", "Delhi"],
                ["Amit Verma", "amit@xyz.com", "XYZ Ltd", "Mumbai"],
            ],
            "VIP": [
                ["ColA", "ColB"],
                ["OnlyText", "vip@vip.com"],
            ],
        }
    )
    up_xlsx = client.post(
        "/api/v1/campaigns/import",
        headers=headers,
        files={"file": ("leads.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_xlsx.status_code == 200
    d_xlsx = up_xlsx.json()["data"]
    assert d_xlsx["file_format"] == "xlsx"
    assert d_xlsx["sheet_names"] == ["Leads", "VIP"]
    assert d_xlsx["selected_sheets"] == ["Leads"]
    assert d_xlsx["detected_mapping"]["email"] == "Contact Email"
    assert d_xlsx["detected_mapping"]["name"] == "Full Name"
    assert d_xlsx["detected_mapping"]["company"] == "Company Name"
    assert "city" in d_xlsx["available_placeholders"]
    assert d_xlsx["mapping_uncertain"] is False

    # Switch worksheet to VIP (where header is uncertain: ColA, ColB)
    sw = client.post(
        "/api/v1/campaigns/import/sheets",
        headers=headers,
        json={"import_id": d_xlsx["import_id"], "selected_sheets": ["VIP"]},
    )
    assert sw.status_code == 200
    assert sw.json()["data"]["selected_sheets"] == ["VIP"]
    assert sw.json()["data"]["mapping_uncertain"] is True

    # 2. Valid SpreadsheetML .xls
    xls_xml = (
        '<?xml version="1.0"?>'
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
        '<Worksheet ss:Name="Contacts"><Table>'
        "<Row><Cell><Data>Name</Data></Cell><Cell><Data>E-mail</Data></Cell></Row>"
        "<Row><Cell><Data>Priya</Data></Cell><Cell><Data>priya@pqr.com</Data></Cell></Row>"
        "</Table></Worksheet></Workbook>"
    ).encode("utf-8")
    up_xls = client.post(
        "/api/v1/campaigns/import",
        headers=headers,
        files={"file": ("contacts.xls", xls_xml, "application/vnd.ms-excel")},
    )
    assert up_xls.status_code == 200
    assert up_xls.json()["data"]["detected_mapping"]["email"] == "E-mail"

    # 3. Valid CSV + Invalid / Empty / Malicious content checks
    csv_bytes = b"Name,Email,Company\nAnanya,ananya@test.com,TestCo\n"
    up_csv = client.post(
        "/api/v1/campaigns/import",
        headers=headers,
        files={"file": ("list.csv", csv_bytes, "text/csv")},
    )
    assert up_csv.status_code == 200
    assert up_csv.json()["data"]["total_rows"] == 1

    # Invalid file extension
    assert (
        client.post(
            "/api/v1/campaigns/import",
            headers=headers,
            files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        ).status_code
        == 400
    )
    # Empty file
    assert (
        client.post(
            "/api/v1/campaigns/import",
            headers=headers,
            files={"file": ("empty.csv", b"", "text/csv")},
        ).status_code
        == 400
    )
    # Fake XLSX magic bytes
    assert (
        client.post(
            "/api/v1/campaigns/import",
            headers=headers,
            files={"file": ("spoof.xlsx", b"NOTAZIP", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        ).status_code
        == 400
    )


def test_validation_personalization_xss_escape_csv_formula_and_ai_generation(client: TestClient, mock_db):
    user = _register(client, "Camp Owner", "owner@example.com")
    headers = _auth(user["access_token"])
    _seed_smtp_account(mock_db, workspace_id=user["workspace"]["id"], owner_user_id=user["user"]["id"])

    # CSV with valid, duplicate (case-insensitive), invalid, missing, missing-name, and XSS/formula payload
    csv_data = (
        "Name,Email,Company,Role\n"
        'Rahul,<script>alert(1)</script>rahul@example.com,ABC Ltd,Manager\n'
        'Rahul Clean,rahul@example.com,ABC Ltd,Manager\n'
        'RAHUL DUP,RAHUL@EXAMPLE.COM,ABC Ltd,Manager\n'
        ',noname@example.com,=CMD("calc"),Director\n'
        'Bad Email,not-an-email,Bad Co,HR\n'
        'Empty Email,,NoMail Co,Intern\n'
        'XSS Hero,xss@example.com,<img src=x onerror="alert(9)">EVIL,Lead\n'
    ).encode("utf-8")

    up = client.post(
        "/api/v1/campaigns/import",
        headers=headers,
        files={"file": ("mix.csv", csv_data, "text/csv")},
    ).json()["data"]

    camp = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "campaign_name": "Spring Promo",
            "sender_account_id": "acc-smtp-bulk",
            "subject_template": 'Hello {{name | default: "there"}} at {{company}} ({{unknown_col}})',
            "body_template": '<p>Hi {{name | default: "there"}}, Role: {{role}}, Org: {{company}}</p><script>bad()</script>',
            "body_format": "html",
            "campaign_type": "marketing",
            "unsubscribe_enabled": True,
        },
    ).json()["data"]
    cid = camp["id"]

    # Import into campaign (must NEVER trigger sending!)
    imp = client.post(
        f"/api/v1/campaigns/{cid}/import-recipients",
        headers=headers,
        json={
            "import_id": up["import_id"],
            "selected_sheets": ["Sheet1"],
            "email_column": "Email",
            "name_column": "Name",
            "company_column": "Company",
            "designation_column": "Role",
            "exclude_duplicates": True,
        },
    )
    assert imp.status_code == 200
    val = imp.json()["data"]["validation"]
    assert val["total_rows"] == 7
    assert val["valid_emails"] == 3  # rahul@example.com, noname@example.com, xss@example.com
    assert val["invalid_emails"] == 2  # <script>..., not-an-email
    assert val["duplicate_emails"] == 1  # RAHUL@EXAMPLE.COM
    assert val["missing_email"] == 1
    assert "unknown_col" in val["unresolved_placeholders"]

    # Campaign must still be VALIDATED (not SENDING/QUEUED)
    assert imp.json()["data"]["campaign"]["status"] == str(CampaignStatus.VALIDATED)

    # Preview recipient index 1 (noname@example.com -> fallback "there" used)
    prev1 = client.get(f"/api/v1/campaigns/{cid}/preview?index=1", headers=headers).json()["data"]
    assert prev1["recipient"]["recipient_email"] == "noname@example.com"
    assert prev1["recipient"]["rendered_subject"].startswith("Hello there at")
    assert "unsubscribe?token=" in prev1["recipient"]["rendered_body"]

    # Preview recipient index 2 (xss@example.com -> script/img tags escaped & template <script> stripped)
    prev2 = client.get(f"/api/v1/campaigns/{cid}/preview?index=2", headers=headers).json()["data"]
    body2 = prev2["recipient"]["rendered_body"]
    assert "<script" not in body2.lower()
    assert "<img" not in body2.lower()
    assert "&lt;img" in body2

    # CSV export formula injection neutralization
    csv_export = client.get(f"/api/v1/campaigns/{cid}/export?mode=clean", headers=headers)
    assert csv_export.status_code == 200
    assert "'=CMD(" in csv_export.text

    # AI campaign template generation via Gemini mock (one template per campaign)
    with patch(
        "app.services.gemini_service.GeminiService.invoke_messages",
        return_value=json.dumps(
            {
                "subject": "Partnering with {{company}}",
                "body": '<p>Hello {{name | default: "there"}},</p><p>Let us connect.</p>',
                "alternative_subjects": ["Quick note for {{name}}", "Opportunity for {{company}}"],
                "used_placeholders": ["name", "company"],
            }
        ),
    ) as mock_ai:
        ai_res = client.post(
            "/api/v1/campaigns/ai/generate-template",
            headers=headers,
            json={
                "campaign_purpose": "Introduce recruitment services",
                "target_audience": "HR Managers",
                "tone": "professional",
                "language": "English",
                "available_placeholders": ["name", "company"],
            },
        )
        assert ai_res.status_code == 200
        assert mock_ai.call_count == 1
        assert "{{company}}" in ai_res.json()["data"]["subject"]


def test_bulk_sending_providers_controls_retries_suppression_and_email_history(client: TestClient, mock_db):
    user = _register(client, "Sender Pro", "pro@example.com")
    headers = _auth(user["access_token"])
    ws_id, uid = user["workspace"]["id"], user["user"]["id"]
    _seed_smtp_account(mock_db, workspace_id=ws_id, owner_user_id=uid, account_id="acc-smtp-1")
    _seed_oauth_account(mock_db, workspace_id=ws_id, owner_user_id=uid, account_id="acc-gmail-1", provider=EmailProvider.GMAIL, email="g@gmail.com")
    _seed_oauth_account(mock_db, workspace_id=ws_id, owner_user_id=uid, account_id="acc-outlook-1", provider=EmailProvider.OUTLOOK, email="o@outlook.com")

    # Suppress one address before import
    sup = client.post("/api/v1/campaigns/suppressions", headers=headers, json={"email": "optout@example.com"})
    assert sup.status_code == 201

    csv_data = (
        "Name,Email,Company\n"
        "One,one@example.com,Co1\n"
        "Two,two@example.com,Co2\n"
        "Three,three@example.com,Co3\n"
        "OptOut,optout@example.com,CoOpt\n"
    ).encode("utf-8")
    up = client.post("/api/v1/campaigns/import", headers=headers, files={"file": ("send.csv", csv_data, "text/csv")}).json()["data"]

    camp = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "campaign_name": "Engine Run",
            "sender_account_id": "acc-smtp-1",
            "subject_template": "Hi {{name}}",
            "body_template": "<p>Hello {{name}} from {{company}}</p>",
            "body_format": "html",
            "batch_size": 2,
            "rate_per_minute": 30,
        },
    ).json()["data"]
    cid = camp["id"]
    client.post(
        f"/api/v1/campaigns/{cid}/import-recipients",
        headers=headers,
        json={"import_id": up["import_id"], "selected_sheets": ["Sheet1"], "email_column": "Email", "name_column": "Name", "company_column": "Company"},
    )

    # Confirm & Queue
    start = client.post(
        f"/api/v1/campaigns/{cid}/send",
        headers=headers,
        json={"confirmed": True, "permission_confirmed": True},
    )
    assert start.status_code == 200
    assert start.json()["data"]["status"] == str(CampaignStatus.QUEUED)

    # Pause & Resume mid-run
    assert client.post(f"/api/v1/campaigns/{cid}/pause", headers=headers).status_code == 200
    worker = BulkSendingWorker(mock_db)
    paused_tick = worker.process_campaign_batch(workspace_id=ws_id, owner_user_id=uid, campaign_id=cid, apply_pacing=False)
    assert paused_tick["processed"] == 0
    assert client.post(f"/api/v1/campaigns/{cid}/resume", headers=headers).status_code == 200

    # Batch 1 (max_items=2): one succeeds, two hits transient rate limit -> requeued
    call_counter = {"n": 0}
    def smtp_side_effect(*, workspace_id, account, payload, attachments, email_id):
        call_counter["n"] += 1
        target = payload.to[0]
        if target == "two@example.com" and call_counter["n"] == 2:
            raise EmailSendingError("Rate limit hit", status_code=429, error_code="RATE_LIMIT_EXCEEDED")
        if target == "three@example.com" and call_counter["n"] == 3:
            raise EmailSendingError("Rejected recipient", status_code=400, error_code="PROVIDER_REJECTED")
        return f"msg-{target}"

    with patch.object(worker.smtp_sender, "send_email", side_effect=smtp_side_effect):
        res1 = worker.process_campaign_batch(workspace_id=ws_id, owner_user_id=uid, campaign_id=cid, max_items=3, apply_pacing=False)
        assert res1["processed"] == 3

    # Clear next_retry_at for immediate deterministic retry verification and retry failed recipient two/three
    mock_db[CAMPAIGN_RECIPIENTS_COLLECTION].update_many({"campaign_id": cid}, {"$set": {"next_retry_at": None}})
    with patch.object(worker.smtp_sender, "send_email", side_effect=smtp_side_effect):
        # Note: recipient "three" was INVALID_RECIPIENT (permanent), so only "two" (QUEUED) runs
        res2 = worker.process_campaign_batch(workspace_id=ws_id, owner_user_id=uid, campaign_id=cid, max_items=5, apply_pacing=False)
        assert res2["processed"] == 1

    ana = client.get(f"/api/v1/campaigns/{cid}/analytics", headers=headers).json()["data"]
    assert ana["campaign"]["sent_count"] == 2
    assert ana["campaign"]["failed_count"] == 1
    assert ana["error_breakdown"].get(str(CampaignErrorCategory.INVALID_RECIPIENT)) == 1

    # Email history shows campaign emails with source="campaign" and ZERO duplicates for two@example.com!
    hist = client.get("/api/v1/email-history?limit=20", headers=headers).json()["data"]
    camp_items = [i for i in hist["items"] if i.get("campaign_id") == cid]
    assert len(camp_items) == 3  # one, two, three (not optout, and two updated in-place on retry)
    assert all(i["source"] == "campaign" and i["campaign_name"] == "Engine Run" for i in camp_items)

    # Signed unsubscribe link adds recipient to suppressions cleanly
    rec_one = mock_db[EMAIL_CAMPAIGNS_COLLECTION].find_one({"_id": cid})
    assert rec_one is not None
    # Trigger public unsubscribe endpoint using personalization token
    from app.services.personalization_service import create_unsubscribe_token
    unsub_tok = create_unsubscribe_token(workspace_id=ws_id, email="one@example.com", campaign_id=cid)
    unsub_resp = client.get(f"/api/v1/campaigns/unsubscribe?token={unsub_tok}")
    assert unsub_resp.status_code == 200
    assert "unsubscribed" in unsub_resp.text.lower()
    sups = client.get("/api/v1/campaigns/suppressions", headers=headers).json()["data"]
    assert any(s["email"] == "one@example.com" for s in sups)

    # Duplicate campaign creates a draft with valid unsuppressed recipients and zero sends
    dup = client.post(f"/api/v1/campaigns/{cid}/duplicate", headers=headers)
    assert dup.status_code == 201
    assert dup.json()["data"]["sent_count"] == 0
    assert dup.json()["data"]["status"] == str(CampaignStatus.VALIDATED)

    # Delete draft
    assert client.delete(f"/api/v1/campaigns/{dup.json()['data']['id']}", headers=headers).status_code == 200

    # Verify Gmail & Outlook dispatch paths cleanly too via worker
    for acc_id, provider_sender in [("acc-gmail-1", worker.gmail_sender), ("acc-outlook-1", worker.outlook_sender)]:
        c_prov = client.post(
            "/api/v1/campaigns",
            headers=headers,
            json={"campaign_name": f"Prov {acc_id}", "sender_account_id": acc_id, "subject_template": "Hi", "body_template": "<p>Body</p>"},
        ).json()["data"]["id"]
        client.post(f"/api/v1/campaigns/{c_prov}/recipients", headers=headers, json={"email": "prov@example.com", "name": "Prov"})
        client.post(f"/api/v1/campaigns/{c_prov}/send", headers=headers, json={"confirmed": True, "permission_confirmed": True})
        with patch.object(provider_sender, "send_email", return_value="prov-id-123") as mock_send:
            out = worker.process_campaign_batch(workspace_id=ws_id, owner_user_id=uid, campaign_id=c_prov, apply_pacing=False)
            assert mock_send.call_count == 1
            assert out["counts"]["sent_count"] == 1


def test_campaign_cross_workspace_isolation_and_scale_performance(client: TestClient, mock_db):
    ensure_indexes(mock_db)
    user_a = _register(client, "User Alpha", "alpha@example.com")
    user_b = _register(client, "User Beta", "beta@example.com")
    hdr_a, hdr_b = _auth(user_a["access_token"]), _auth(user_b["access_token"])

    _seed_smtp_account(mock_db, workspace_id=user_a["workspace"]["id"], owner_user_id=user_a["user"]["id"], account_id="acc-a")
    camp_a = client.post(
        "/api/v1/campaigns",
        headers=hdr_a,
        json={"campaign_name": "Alpha Only", "sender_account_id": "acc-a", "subject_template": "Sub", "body_template": "<p>Body</p>"},
    ).json()["data"]["id"]

    # User B must be blocked on every User A campaign resource
    assert client.get(f"/api/v1/campaigns/{camp_a}", headers=hdr_b).status_code == 404
    assert client.put(f"/api/v1/campaigns/{camp_a}", headers=hdr_b, json={"campaign_name": "Hijack"}).status_code == 404
    assert client.delete(f"/api/v1/campaigns/{camp_a}", headers=hdr_b).status_code == 404
    assert client.get(f"/api/v1/campaigns/{camp_a}/analytics", headers=hdr_b).status_code == 404
    assert client.get(f"/api/v1/campaigns/{camp_a}/export?mode=all", headers=hdr_b).status_code == 404
    assert client.post(f"/api/v1/campaigns/{camp_a}/pause", headers=hdr_b).status_code == 404
    assert client.post(
        "/api/v1/campaigns",
        headers=hdr_b,
        json={"campaign_name": "Steal Sender", "sender_account_id": "acc-a"},
    ).status_code == 403

    # Performance benchmark: 1,000-recipient CSV parse + import + paginated listing
    rows_csv = ["Name,Email,Company"] + [f"User {i},bulk{i}@perf.example.com,Corp {i % 25}" for i in range(1000)]
    t0 = time.perf_counter()
    up_big = client.post(
        "/api/v1/campaigns/import",
        headers=hdr_a,
        files={"file": ("1000.csv", "\n".join(rows_csv).encode("utf-8"), "text/csv")},
    )
    assert up_big.status_code == 200
    parse_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    imp_big = client.post(
        f"/api/v1/campaigns/{camp_a}/import-recipients",
        headers=hdr_a,
        json={"import_id": up_big.json()["data"]["import_id"], "selected_sheets": ["Sheet1"], "email_column": "Email", "name_column": "Name", "company_column": "Company"},
    )
    assert imp_big.status_code == 200
    assert imp_big.json()["data"]["validation"]["valid_emails"] == 1000
    import_ms = (time.perf_counter() - t1) * 1000.0

    t2 = time.perf_counter()
    page1 = client.get(f"/api/v1/campaigns/{camp_a}/recipients?page=25&limit=20", headers=hdr_a)
    assert page1.status_code == 200
    assert len(page1.json()["data"]["items"]) == 20
    page_ms = (time.perf_counter() - t2) * 1000.0

    print(f"\n[Bulk 1000 Recipients Benchmark] parse={parse_ms:.1f}ms import={import_ms:.1f}ms page_query={page_ms:.1f}ms")
    assert parse_ms < 3000.0
    assert import_ms < 5000.0
    assert page_ms < 500.0


def test_scheduled_campaign_and_scheduled_compose_auto_dispatch_and_attachments(client: TestClient, mock_db):
    """Verify scheduled campaigns, scheduled 1-to-1 messages, cancellation, and campaign attachments."""
    from datetime import timedelta
    from app.models.collections import DOCUMENTS_COLLECTION
    from app.models.enums import (
        CloudinaryDeliveryType,
        CloudinaryResourceType,
        DocumentStatus,
        DocumentUploadStatus,
        EmailSendStatus,
    )
    from app.services.attachment_service import ResolvedAttachment

    user = _register(client, "Schedule User", "sched@example.com")
    headers = _auth(user["access_token"])
    ws_id, uid = user["workspace"]["id"], user["user"]["id"]
    _seed_smtp_account(mock_db, workspace_id=ws_id, owner_user_id=uid, account_id="acc-sched-smtp")

    now = utc_now()
    mock_db[DOCUMENTS_COLLECTION].insert_one(
        {
            "_id": "doc-sched-1",
            "workspace_id": ws_id,
            "owner_user_id": uid,
            "original_filename": "brochure.pdf",
            "file_extension": "pdf",
            "mime_type": "application/pdf",
            "file_size": 120,
            "storage_provider": "cloudinary",
            "cloudinary_asset_id": "asset-sched-1",
            "cloudinary_public_id": f"workspaces/{ws_id}/docs/doc-sched-1",
            "cloudinary_resource_type": str(CloudinaryResourceType.RAW),
            "cloudinary_delivery_type": str(CloudinaryDeliveryType.AUTHENTICATED),
            "upload_status": str(DocumentUploadStatus.COMPLETED),
            "document_status": str(DocumentStatus.AVAILABLE),
            "preview_supported": False,
            "is_deleted": False,
            "created_at": now,
            "updated_at": now,
        }
    )

    past_iso = (now - timedelta(minutes=10)).isoformat()
    future_iso = (now + timedelta(minutes=15)).isoformat()

    # 1. Past scheduled_at rejected for both compose and campaigns
    bad_compose = client.post(
        "/api/v1/emails/send",
        headers=headers,
        json={
            "email_account_id": "acc-sched-smtp",
            "to": ["person@example.com"],
            "subject": "Past",
            "body": "<p>Nope</p>",
            "body_type": "html",
            "scheduled_at": past_iso,
        },
    )
    assert bad_compose.status_code == 400
    assert bad_compose.json()["error"]["code"] == "INVALID_SCHEDULE_TIME"

    # 2. Schedule 1-to-1 email -> QUEUED -> cancel works -> schedule second -> due worker dispatches automatically
    sched_cancel = client.post(
        "/api/v1/emails/send",
        headers=headers,
        json={
            "email_account_id": "acc-sched-smtp",
            "to": ["cancel@example.com"],
            "subject": "Cancel Me",
            "body": "<p>Later</p>",
            "body_type": "html",
            "scheduled_at": future_iso,
        },
    )
    assert sched_cancel.status_code == 200
    assert sched_cancel.json()["data"]["status"] == str(EmailSendStatus.QUEUED)
    cancel_id = sched_cancel.json()["data"]["email_id"]

    worker = BulkSendingWorker(mock_db)
    # Not due yet -> worker tick does nothing
    assert worker.run_single_tick(apply_pacing=False) is None

    # Cancel scheduled 1-to-1 email
    cancelled_resp = client.post(f"/api/v1/emails/cancel-scheduled/{cancel_id}", headers=headers)
    assert cancelled_resp.status_code == 200
    assert cancelled_resp.json()["data"]["error_code"] == "SCHEDULE_CANCELLED"

    # Schedule second 1-to-1 email, then fast-forward scheduled_at to past and verify worker sends automatically
    sched_ok = client.post(
        "/api/v1/emails/send",
        headers=headers,
        json={
            "email_account_id": "acc-sched-smtp",
            "to": ["auto@example.com"],
            "subject": "Auto Send",
            "body": "<p>Arrive on time</p>",
            "body_type": "html",
            "scheduled_at": future_iso,
        },
    )
    assert sched_ok.status_code == 200
    auto_id = sched_ok.json()["data"]["email_id"]
    mock_db[EMAIL_HISTORY_COLLECTION].update_one(
        {"_id": auto_id},
        {"$set": {"scheduled_at": now - timedelta(seconds=5)}},
    )
    with patch.object(worker.smtp_sender, "send_email", return_value="smtp-auto-1") as mock_smtp:
        tick = worker.run_single_tick(apply_pacing=False)
        assert tick is not None and tick["kind"] == "scheduled_compose" and tick["sent"] is True
        assert mock_smtp.call_count == 1
    assert mock_db[EMAIL_HISTORY_COLLECTION].find_one({"_id": auto_id})["status"] == str(EmailSendStatus.SENT)

    # 3. Schedule Bulk Campaign with attachment -> pauses/resumes preserving schedule -> due tick auto-sends
    camp = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "campaign_name": "Scheduled Launch",
            "sender_account_id": "acc-sched-smtp",
            "subject_template": "Launch {{name}}",
            "body_template": "<p>Hi {{name}}</p>",
            "body_format": "html",
            "attachment_ids": ["doc-sched-1"],
        },
    ).json()["data"]
    cid = camp["id"]
    client.post(f"/api/v1/campaigns/{cid}/recipients", headers=headers, json={"email": "vip@example.com", "name": "VIP"})

    # Reject past schedule on campaign confirm
    assert (
        client.post(
            f"/api/v1/campaigns/{cid}/send",
            headers=headers,
            json={"confirmed": True, "permission_confirmed": True, "scheduled_at": past_iso},
        ).status_code
        == 400
    )

    conf = client.post(
        f"/api/v1/campaigns/{cid}/send",
        headers=headers,
        json={"confirmed": True, "permission_confirmed": True, "scheduled_at": future_iso},
    )
    assert conf.status_code == 200
    assert conf.json()["data"]["status"] == str(CampaignStatus.SCHEDULED)

    # Pause and resume preserves future scheduled status
    assert client.post(f"/api/v1/campaigns/{cid}/pause", headers=headers).status_code == 200
    resumed = client.post(f"/api/v1/campaigns/{cid}/resume", headers=headers)
    assert resumed.status_code == 200
    assert resumed.json()["data"]["status"] == str(CampaignStatus.SCHEDULED)

    # Not due yet -> worker does NOT send prematurely
    assert worker.run_single_tick(apply_pacing=False) is None

    # Fast-forward scheduled_at on job to past -> worker auto-sends WITH resolved attachment!
    mock_db[CAMPAIGN_JOBS_COLLECTION].update_one(
        {"campaign_id": cid},
        {"$set": {"scheduled_at": now - timedelta(seconds=5)}},
    )
    dummy_att = [
        ResolvedAttachment(
            document_id="doc-sched-1",
            filename="brochure.pdf",
            mime_type="application/pdf",
            size_bytes=120,
            content=b"%PDF-1.4...",
        )
    ]
    with (
        patch.object(worker.attachments, "resolve_and_fetch_attachments", return_value=dummy_att) as mock_att,
        patch.object(worker.smtp_sender, "send_email", return_value="camp-att-msg-1") as mock_camp_smtp,
    ):
        camp_tick = worker.run_single_tick(apply_pacing=False)
        assert camp_tick is not None and camp_tick["counts"]["sent_count"] == 1
        assert mock_att.call_count == 1
        assert mock_camp_smtp.call_count == 1
    assert mock_db[EMAIL_CAMPAIGNS_COLLECTION].find_one({"_id": cid})["status"] == str(CampaignStatus.COMPLETED)
