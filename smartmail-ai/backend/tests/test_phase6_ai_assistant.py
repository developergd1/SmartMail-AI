"""Phase 6 tests: AI Email Assistant generation, HTML formatting, rewrite/tone/language, conversations, and CSV/Excel recipient extraction."""

import base64
import io
import json
from unittest.mock import MagicMock, patch
import zipfile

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
def configure_ai_test_env(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-only-dummy-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemma-4-31b-it")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _register_and_auth_headers(client: TestClient, *, full_name: str, email: str) -> dict[str, str]:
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
    token = data["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _build_minimal_xlsx(rows: list[list[str]]) -> bytes:
    """Build a valid minimal OOXML .xlsx workbook in memory."""
    sheet_rows_xml: list[str] = []
    for row_idx, row in enumerate(rows, start=1):
        cells_xml: list[str] = []
        for col_idx, val in enumerate(row):
            col_letter = chr(ord("A") + col_idx)
            escaped = (
                val.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
            )
            cells_xml.append(
                f'<c r="{col_letter}{row_idx}" t="inlineStr"><is><t>{escaped}</t></is></c>'
            )
        sheet_rows_xml.append(f'<row r="{row_idx}">{"".join(cells_xml)}</row>')

    worksheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows_xml)}</sheetData>'
        "</worksheet>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Leads" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        zf.writestr("xl/worksheets/sheet1.xml", worksheet_xml)
    return buf.getvalue()


def test_generate_html_email_sanitizes_and_persists_conversation(client: TestClient):
    headers = _register_and_auth_headers(client, full_name="Aman Sharma", email="aman.ai@example.com")

    mock_json = (
        '{"subject": "Demo Follow-Up\\n", '
        '"body": "<p>Hi Team,</p><script>alert(1)</script><p>Thanks for joining <strong>today\'s demo</strong>.</p>", '
        '"tone": "professional", "language": "English"}'
    )
    with patch("app.services.gemini_service.GeminiService.invoke_messages", return_value=mock_json):
        res = client.post(
            "/api/v1/ai-assistant/generate",
            headers=headers,
            json={
                "prompt": "Write an HTML follow up email after a product demo",
                "tone": "professional",
                "language": "English",
                "body_format": "html",
            },
        )

    assert res.status_code == 200
    payload = res.json()
    assert payload["success"] is True
    data = payload["data"]
    assert data["subject"] == "Demo Follow-Up"
    assert data["body_type"] == "html"
    assert "<script>" not in data["body"]
    assert "<strong>today's demo</strong>" in data["body"]
    assert data["conversation_id"]

    # Verify conversation history persisted and isolated
    conv_res = client.get(
        f"/api/v1/ai-assistant/conversations/{data['conversation_id']}",
        headers=headers,
    )
    assert conv_res.status_code == 200
    assert len(conv_res.json()["data"]["messages"]) == 2


def test_ai_assistant_refuses_non_email_requests(client: TestClient):
    headers = _register_and_auth_headers(client, full_name="Riya Sen", email="riya.ai@example.com")
    refusal = '{"refused": true, "reason": "SmartMail AI Assistant only generates and refines emails."}'

    with patch("app.services.gemini_service.GeminiService.invoke_messages", return_value=refusal):
        res = client.post(
            "/api/v1/ai-assistant/generate",
            headers=headers,
            json={
                "prompt": "Write a python binary search algorithm",
                "tone": "professional",
                "language": "English",
                "body_format": "html",
            },
        )

    assert res.status_code == 400
    assert "only generates" in res.json()["detail"].lower()


def test_rewrite_tone_and_language_endpoints_and_workspace_isolation(client: TestClient):
    headers_a = _register_and_auth_headers(client, full_name="User A", email="usera.ai@example.com")
    headers_b = _register_and_auth_headers(client, full_name="User B", email="userb.ai@example.com")

    with patch(
        "app.services.gemini_service.GeminiService.invoke_messages",
        return_value='{"subject": "Project Status", "body": "<p>Hello, please share the update.</p>", "tone": "professional", "language": "English"}',
    ):
        gen_res = client.post(
            "/api/v1/ai-assistant/generate",
            headers=headers_a,
            json={"prompt": "Ask for project update", "body_format": "html"},
        )
    conv_id = gen_res.json()["data"]["conversation_id"]

    # Rewrite in the same conversation
    with patch(
        "app.services.gemini_service.GeminiService.invoke_messages",
        return_value="Subject: Project Status Update\n\n<p>Hi Team, could you share today's status?</p>",
    ):
        rew_res = client.post(
            "/api/v1/ai-assistant/rewrite",
            headers=headers_a,
            json={
                "existing_email": "<p>Hello, please share the update.</p>",
                "improvement_instruction": "Make it concise",
                "subject": "Project Status",
                "body_format": "html",
                "conversation_id": conv_id,
            },
        )
    assert rew_res.status_code == 200
    assert rew_res.json()["data"]["subject"] == "Project Status Update"
    assert "<p>Hi Team" in rew_res.json()["data"]["body"]

    # Tone conversion
    with patch(
        "app.services.gemini_service.GeminiService.invoke_messages",
        return_value="<p>Hey Team, hope you're doing great! Quick check-in on the update.</p>",
    ):
        tone_res = client.post(
            "/api/v1/ai-assistant/tone",
            headers=headers_a,
            json={
                "existing_email": "<p>Hi Team</p>",
                "target_tone": "friendly",
                "subject": "Project Status Update",
                "body_format": "html",
                "conversation_id": conv_id,
            },
        )
    assert tone_res.status_code == 200
    assert tone_res.json()["data"]["tone"] == "friendly"

    # Language conversion to Hinglish
    with patch(
        "app.services.gemini_service.GeminiService.invoke_messages",
        return_value="<p>Hi Team, please project ka update share kar dijiye.</p>",
    ):
        lang_res = client.post(
            "/api/v1/ai-assistant/language",
            headers=headers_a,
            json={
                "existing_email": "<p>Hi Team</p>",
                "target_language": "Hinglish",
                "subject": "Project Status Update",
                "body_format": "html",
                "conversation_id": conv_id,
            },
        )
    assert lang_res.status_code == 200
    assert lang_res.json()["data"]["language"] == "Hinglish"

    # User B cannot read or delete User A's conversation
    assert client.get(f"/api/v1/ai-assistant/conversations/{conv_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/ai-assistant/conversations/{conv_id}", headers=headers_b).status_code == 404


def test_extract_recipients_from_csv_and_xlsx(client: TestClient):
    headers = _register_and_auth_headers(client, full_name="Csv Tester", email="csv.ai@example.com")

    csv_bytes = (
        "Name,Email,Company\n"
        "Alice,alice@acme.com,Acme\n"
        "Bob,bob@beta.io,Beta\n"
        "Alice Dup,ALICE@acme.com,Acme\n"
        "Bad Row,not-an-email,None\n"
    ).encode("utf-8")

    csv_res = client.post(
        "/api/v1/ai-assistant/recipients/extract",
        headers=headers,
        files={"file": ("contacts.csv", csv_bytes, "text/csv")},
    )
    assert csv_res.status_code == 200
    csv_data = csv_res.json()["data"]
    assert csv_data["valid_count"] == 2
    assert csv_data["duplicate_count"] == 1
    assert csv_data["invalid_count"] == 1
    assert [item["email"] for item in csv_data["recipients"]] == [
        "alice@acme.com",
        "bob@beta.io",
    ]
    assert len(csv_data["duplicates"]) == 1
    assert csv_data["duplicates"][0]["email"] == "alice@acme.com"
    assert csv_data["duplicates"][0]["first_seen_row"] == 2
    assert csv_data["duplicates"][0]["row_number"] == 4
    assert len(csv_data["invalid_items"]) == 1
    assert csv_data["invalid_items"][0]["raw_value"] == "not-an-email"
    assert csv_data["invalid_items"][0]["name"] == "Bad Row"
    assert csv_data["invalid_items"][0]["row_number"] == 5

    xlsx_bytes = _build_minimal_xlsx(
        [
            ["Full Name", "Email Address", "Company"],
            ["Priya Nair", "priya@growthindia.in", "Growth India"],
            ["Rohan Das", "rohan@example.org", "Example Org"],
        ]
    )
    xlsx_res = client.post(
        "/api/v1/ai-assistant/recipients/extract",
        headers=headers,
        files={
            "file": (
                "leads.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert xlsx_res.status_code == 200
    xlsx_data = xlsx_res.json()["data"]
    assert xlsx_data["file_format"] == "xlsx"
    assert xlsx_data["valid_count"] == 2
    assert [item["email"] for item in xlsx_data["recipients"]] == [
        "priya@growthindia.in",
        "rohan@example.org",
    ]


def test_extract_recipients_handles_large_files_decoy_columns_and_any_email_format(client: TestClient):
    headers = _register_and_auth_headers(client, full_name="Large Csv", email="large.csv@example.com")

    # Semicolon-delimited CSV with decoy "Email Status" column, @handle, formatted "Name <email>", and >5000 rows
    lines = ["Email Status;Handle;Contact Info;Company"]
    lines.append("Verified;@hrteam;\"HR Desk <hr@company.co.in>\";Growth India")
    lines.append("Active;@ops;mailto:ops+alerts@startup.io;Startup")
    for idx in range(5050):
        lines.append(f"Active;@user{idx};user{idx}@domain{idx % 10}.org;Org{idx}")
    large_csv = "\n".join(lines).encode("utf-8")

    res = client.post(
        "/api/v1/ai-assistant/recipients/extract",
        headers=headers,
        files={"file": ("HR Curated List BM.csv", large_csv, "text/csv")},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total_rows"] == 5052
    assert data["valid_count"] == 5052
    assert data["invalid_count"] == 0
    assert data["recipients"][0]["email"] == "hr@company.co.in"
    assert data["recipients"][1]["email"] == "ops+alerts@startup.io"


def test_generate_email_supports_medium_and_long_prompts_without_500(client: TestClient):
    headers = _register_and_auth_headers(client, full_name="Long Prompt", email="long.prompt@example.com")

    mock_json = (
        '{"subject": "Application for AI Engineer Role", '
        '"body": "<p>Dear Hiring Team,</p><p>Please find my profile summary below.</p>", '
        '"tone": "professional", "language": "English"}'
    )
    # Test both 700-char (previously hit 500 ValidationError) and 2500-char (previously hit 1500 cap)
    for length in (700, 2500):
        long_prompt = "Write a job application email for AI Engineer. About me: " + ("Python FastAPI LangChain Gemini " * (length // 32))
        with patch("app.services.gemini_service.GeminiService.invoke_messages", return_value=mock_json):
            res = client.post(
                "/api/v1/ai-assistant/generate",
                headers=headers,
                json={
                    "prompt": long_prompt,
                    "tone": "professional",
                    "language": "English",
                    "body_format": "html",
                },
            )
        assert res.status_code == 200
        assert res.json()["data"]["subject"] == "Application for AI Engineer Role"


def test_stream_email_generation_emits_incremental_deltas_and_done(client: TestClient):
    headers = _register_and_auth_headers(client, full_name="Stream User", email="stream.ai@example.com")

    chunks = [
        "Subject: AI Engineer",
        " Job Application\n\n",
        "<p>Dear Hiring Manager,</p>",
        "<script>alert(1)</script><p>I am excited to apply.</p>",
    ]
    with patch("app.services.gemini_service.GeminiService.stream_messages", return_value=iter(chunks)):
        res = client.post(
            "/api/v1/ai-assistant/generate/stream",
            headers=headers,
            json={
                "prompt": "Write a job application email for AI Engineer",
                "tone": "professional",
                "language": "English",
                "body_format": "html",
            },
        )

    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]
    body_text = res.text
    assert "event: delta" in body_text
    assert "event: done" in body_text
    assert "<script>" not in body_text.split("event: done", 1)[1]
    assert "AI Engineer Job Application" in body_text
    assert "I am excited to apply." in body_text


def test_end_to_end_ai_stream_to_send_history_and_markdown_resilience(client: TestClient, mock_db, monkeypatch):
    """End-to-end flow: register -> seed SMTP -> extract CSV -> stream (with markdown **Subject:**) -> send -> verify history."""
    key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    get_settings.cache_clear()

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Aman Sharma",
            "email": "aman.e2e@example.com",
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
        },
    ).json()
    mock_db[USERS_COLLECTION].update_one(
        {"_id": reg["user"]["id"]},
        {"$set": {"approval_status": "approved"}},
    )
    token = reg["access_token"]
    ws_id = reg["workspace"]["id"]
    uid = reg["user"]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # Seed connected SMTP account
    now = utc_now()
    enc_pw = encrypt_credential("smtp-secret-pw", workspace_id=ws_id, provider="smtp")
    mock_db[EMAIL_ACCOUNTS_COLLECTION].insert_one(
        {
            "_id": "acc-e2e-smtp",
            "workspace_id": ws_id,
            "owner_user_id": uid,
            "provider": str(EmailProvider.SMTP),
            "email_address": "aman@growthindia.in",
            "display_name": "Aman Sharma",
            "account_status": str(EmailAccountStatus.CONNECTED),
            "smtp_host": "smtp.growthindia.in",
            "smtp_port": 587,
            "smtp_encryption": str(SmtpEncryptionType.STARTTLS),
            "smtp_username": "aman@growthindia.in",
            "encrypted_smtp_password": enc_pw,
            "connected_at": now,
            "last_validated_at": now,
            "last_error_code": None,
            "created_at": now,
            "updated_at": now,
        }
    )

    # 1. Extract recipients from messy CSV
    csv_bytes = (
        "Name,Contact,Company\n"
        "HR Team,\"HR Desk <hr@acme.co.in>\",Acme\n"
        "Talent,careers@beta.io,Beta\n"
    ).encode("utf-8")
    extract_res = client.post(
        "/api/v1/ai-assistant/recipients/extract",
        headers=headers,
        files={"file": ("hr_list.csv", csv_bytes, "text/csv")},
    )
    assert extract_res.status_code == 200
    extracted_emails = [r["email"] for r in extract_res.json()["data"]["recipients"]]
    assert extracted_emails == ["hr@acme.co.in", "careers@beta.io"]

    # 2. Stream realistic job application email where model outputs markdown **Subject:**
    realistic_prompt = (
        "Write an HTML job application email for AI Engineer post.\n"
        "About me: Aman Sharma, AI Engineer | Generative AI, FastAPI, LangChain, Gemini.\n"
        "Location: Jaipur, Rajasthan, India | aman2626786@gmail.com"
    )
    chunks = [
        "**Subject:** Application for AI Engineer Position\n\n",
        "<p>Dear Hiring Team,</p>",
        "<p>I am writing to apply for the <strong>AI Engineer</strong> role.</p>",
    ]
    with patch("app.services.gemini_service.GeminiService.stream_messages", return_value=iter(chunks)):
        stream_res = client.post(
            "/api/v1/ai-assistant/generate/stream",
            headers=headers,
            json={"prompt": realistic_prompt, "tone": "professional", "language": "English", "body_format": "html"},
        )
    assert stream_res.status_code == 200
    done_line = [ln for ln in stream_res.text.splitlines() if ln.startswith("data: ")][-1]
    done_payload = json.loads(done_line[6:])
    draft = done_payload["data"]
    assert draft["subject"] == "Application for AI Engineer Position"
    assert "<strong>AI Engineer</strong>" in draft["body"]

    # 3. Dispatch generated email via /emails/send
    with patch("app.services.smtp_sending_service.SMTPSendingService.send_email", return_value="smtp-msg-e2e-1"):
        send_res = client.post(
            "/api/v1/emails/send",
            headers=headers,
            json={
                "email_account_id": "acc-e2e-smtp",
                "to": extracted_emails,
                "cc": [],
                "bcc": [],
                "subject": draft["subject"],
                "body": draft["body"],
                "body_type": draft["body_type"],
                "attachments": [],
            },
        )
    assert send_res.status_code == 200
    assert send_res.json()["data"]["status"] == "sent"
    assert send_res.json()["data"]["recipient_count"] == 2

    # 4. Verify Email History + Dashboard Recent Activity reflect the sent email
    history_res = client.get("/api/v1/email-history", headers=headers)
    assert history_res.status_code == 200
    assert history_res.json()["data"]["counts"]["sent"] == 1
    assert history_res.json()["data"]["items"][0]["subject"] == "Application for AI Engineer Position"

    activity_res = client.get("/api/v1/dashboard/recent-activity", headers=headers)
    assert activity_res.status_code == 200
    assert any("Application for AI Engineer Position" in item["description"] for item in activity_res.json()["data"]["items"])


def test_gemini_timeout_default_is_at_least_120_seconds(monkeypatch):
    monkeypatch.delenv("GEMINI_TIMEOUT_SECONDS", raising=False)
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.gemini_timeout_seconds == 120.0
