# SmartMail AI — Email Sending & Delivery (Phase 7)

## Architecture

Phase 7 implements provider-independent outbound email delivery through a workspace-isolated pipeline:

1. **Authentication & Ownership**: Every request requires a verified Bearer JWT (`get_current_auth_context`). `workspace_id` and `owner_user_id` are derived strictly on the server. Connected `email_account_id` and `attachments` (`document_id`s) are verified against the authenticated user's workspace.
2. **Validation & Sanitization** (`app/services/email_validation_service.py`):
   - Validates recipient syntax (`to`, `cc`, `bcc`), requires at least 1 recipient, and caps total recipients (`EMAIL_MAX_RECIPIENTS`, default `50`).
   - Deduplicates addresses with `To → CC → BCC` priority so BCC recipients never leak into visible headers.
   - Blocks CR/LF/NUL header injection in sender, subject, and recipient fields.
   - Sanitizes HTML using an allowlist parser (`sanitize_html_content`) that strips `<script>`, `<iframe>`, `<object>`, `<embed>`, `<form>`, `<style>`, `on*=` handlers, and `javascript:` / `data:` URIs.
3. **Attachments** (`app/services/attachment_service.py`):
   - Verifies each `document_id` belongs to the workspace (`is_deleted=false`, `document_status="available"`) and matches `ALLOWED_EXTENSION_MIMES`.
   - Generates short-lived signed Cloudinary delivery URLs (`type="authenticated"`) and streams bytes in memory with bounded size checks. Never accepts arbitrary external URLs.
4. **Provider Dispatch** (`app/services/email_sending_service.py`):
   - **Gmail** (`GmailSendingService`): Refreshes OAuth tokens on demand via `TokenManagerService` and calls `POST https://gmail.googleapis.com/gmail/v1/users/me/messages/send` using RFC 2822 base64url MIME.
   - **Outlook** (`OutlookSendingService`): Refreshes OAuth tokens via `TokenManagerService` and calls Microsoft Graph `POST https://graph.microsoft.com/v1.0/me/sendMail`.
   - **Custom SMTP** (`SMTPSendingService`): Decrypts AES-256-GCM credentials, establishes TLS/STARTTLS with `ssl.create_default_context()` (certificate verification always enabled), omits the `Bcc` MIME header, and delivers via `smtplib`.
5. **History & Idempotency** (`app/repositories/email_history_repository.py`):
   - Records metadata in `email_history` (storing only `body_preview`, never tokens/passwords/full attachment bytes).
   - Enforces duplicate submission protection via `(workspace_id, idempotency_key)`.

---

## Required Provider Scopes & SMTP Settings

- **Gmail**: `openid`, `email`, `profile`, `https://www.googleapis.com/auth/gmail.send`
- **Outlook**: `openid`, `profile`, `email`, `offline_access`, `User.Read`, `Mail.Send`
- **Custom SMTP**: Verified host, port (`465` for `ssl_tls` or `587` for `starttls`), username, and password/App Password configured in **Settings → Email Accounts**.

---

## Attachment Restrictions

| Limit | Default |
| --- | --- |
| Max attachments per email | `10` (`EMAIL_MAX_ATTACHMENTS`) |
| Global max total size | `20 MB` (`EMAIL_MAX_TOTAL_ATTACHMENT_MB`) |
| Gmail max attachment size | `25 MB` (`GMAIL_MAX_ATTACHMENT_MB`, capped by global `20 MB`) |
| Outlook Graph `sendMail` max | `3 MB` (`OUTLOOK_MAX_ATTACHMENT_MB`) |
| SMTP max attachment size | `20 MB` (`SMTP_MAX_ATTACHMENT_MB`) |

---

## API Endpoints

### `POST /api/v1/emails/send`

Request:
```json
{
  "email_account_id": "account_id",
  "to": ["recipient@example.com"],
  "cc": [],
  "bcc": [],
  "subject": "Meeting Reminder",
  "body": "<p>Hello, this is a reminder.</p>",
  "body_type": "html",
  "attachments": ["document_id"],
  "idempotency_key": "optional-client-uuid"
}
```

Response (`200 OK`):
```json
{
  "success": true,
  "message": "Email sent successfully.",
  "data": {
    "email_id": "internal_email_id",
    "provider_message_id": "provider_message_id",
    "email_account_id": "account_id",
    "provider": "gmail",
    "status": "sent",
    "recipient_count": 1,
    "sent_at": "2026-12-24T17:00:00Z"
  }
}
```

### `GET /api/v1/emails/sending-status/{email_id}`
Returns the authenticated owner's sending record (`status`: `queued` | `sending` | `sent` | `failed`, `bcc_count` without exposing raw BCC addresses).

### `GET /api/v1/emails/history?limit=20`
Returns recent workspace sending records for the authenticated user.

---

## Error Codes

Errors return:
```json
{
  "success": false,
  "message": "Human-readable error description",
  "error": { "code": "ERROR_CODE" }
}
```

| Code | Meaning |
| --- | --- |
| `EMAIL_ACCOUNT_NOT_FOUND` | Account does not exist or belongs to another workspace |
| `EMAIL_ACCOUNT_DISCONNECTED` | Account is disconnected |
| `EMAIL_ACCOUNT_REAUTH_REQUIRED` | OAuth token revoked/expired or credentials unreadable |
| `SMTP_AUTH_FAILED` / `SMTP_TLS_FAILED` | SMTP authentication or TLS certificate verification failed |
| `PROVIDER_RATE_LIMIT` | Gmail or Microsoft Graph quota/throttling reached |
| `PROVIDER_REJECTED` / `PROVIDER_UNAVAILABLE` | Provider rejected payload or is unreachable |
| `INVALID_RECIPIENT` / `RECIPIENT_REQUIRED` / `TOO_MANY_RECIPIENTS` | Recipient validation failure |
| `HEADER_INJECTION_DETECTED` | CR/LF/NUL control characters in headers |
| `ATTACHMENT_ACCESS_DENIED` / `UNSUPPORTED_ATTACHMENT` / `ATTACHMENT_SIZE_LIMIT_EXCEEDED` | Attachment ownership, format, or size failure |
| `DUPLICATE_SUBMISSION` | Matching `idempotency_key` already sent or in flight |
| `DATABASE_PERSISTENCE_WARNING` | Provider accepted email, but MongoDB history write failed |

---

## Manual Integration Testing Procedure

### Prerequisites
1. Start MongoDB, FastAPI (`uvicorn app.main:app --reload --port 8000`), and Vite (`npm run dev`).
2. Register/sign in at `/login` and upload a small PDF (`< 2 MB`) at `/documents`.

### 1. Gmail Sending Test
1. Go to **Settings → Email Accounts** and connect Gmail (`Continue` through OAuth consent).
2. Navigate to **Compose Email** (`/compose`), select the connected Gmail account.
3. Add a `To`, `CC`, and `BCC` recipient, enter Subject/Body, attach the uploaded PDF, click **Send Email → Confirm & Send**.
4. Verify status shows `SENT`, check Gmail Sent folder, and confirm the `To`/`CC` recipients do **not** see the `BCC` address.

### 2. Outlook Sending Test
1. Configure `MICROSOFT_CLIENT_ID` and `MICROSOFT_CLIENT_SECRET` in `backend/.env` and connect Outlook in **Settings**.
2. Repeat Compose Email with an attachment under `3 MB` and confirm delivery in Outlook Sent Items.

### 3. Custom SMTP Sending Test
1. Connect a Custom SMTP account (e.g., Gmail App Password with `smtp.gmail.com`, port `587` `STARTTLS` or `465` `SSL/TLS`) in **Settings**.
2. Send a test email from `/compose` with `To`, `CC`, `BCC`, and an attachment; verify `SENT` status and confirm `BCC` privacy on received copies.
