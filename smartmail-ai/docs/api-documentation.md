# SmartMail AI — API Documentation (Phases 1–5)

Base URL: `http://localhost:8000/api/v1`

Protected routes require `Authorization: Bearer <access_token>`. Refresh and logout endpoints use the `HttpOnly` cookie (`smartmail_refresh_token` by default). All tenant-scoped queries derive `workspace_id` strictly from the verified JWT context.

---

## 1. Health, Auth, User Profile & Platform Admin (Phases 1–2)

- **Health**: `GET /api/v1/health`, `GET /api/v1/health/database`
- **Auth**: `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `POST /api/v1/auth/forgot-password`, `POST /api/v1/auth/reset-password`
- **User Profile**: `GET /api/v1/users/me`, `PATCH /api/v1/users/me`, `POST /api/v1/users/me/change-password`
- **Platform Super Admin**: `GET /api/v1/admin/users`, `GET /api/v1/admin/users/{user_id}`, `PATCH /api/v1/admin/users/{user_id}/status`

---

## 2. Dashboard Endpoints (Phase 3)

- `GET /api/v1/dashboard/overview` — Workspace statistics (`total_emails_sent`, `total_emails_received`, `total_drafts` remain `value: null, available: false` until Phases 7/8; `connected_accounts` and `stored_documents` return real `available: true` workspace counts).
- `GET /api/v1/dashboard/connected-accounts` — Active workspace connected accounts.
- `GET /api/v1/dashboard/recent-activity?limit=10&offset=0` — Paginated real workspace activity (`email_account_connected`, `document_uploaded`, `document_deleted`, etc.).

---

## 3. Email Account Integration Endpoints (Phase 4)

- **Gmail OAuth**: `GET /api/v1/email-accounts/gmail/connect`, `GET /api/v1/email-accounts/gmail/callback`
- **Outlook OAuth**: `GET /api/v1/email-accounts/outlook/connect`, `GET /api/v1/email-accounts/outlook/callback`
- **SMTP**: `POST /api/v1/email-accounts/smtp/test`, `POST /api/v1/email-accounts/smtp/connect`
- **Account Management**: `GET /api/v1/email-accounts`, `GET /api/v1/email-accounts/{account_id}`, `POST /api/v1/email-accounts/{account_id}/validate`, `DELETE /api/v1/email-accounts/{account_id}`

---

## 4. Document Management Endpoints (Phase 5)

All document endpoints require a verified Bearer token (`get_current_auth_context`) and enforce `workspace_id` isolation.

### Configuration

#### `GET /api/v1/documents/config`
Returns non-secret upload policy and Cloudinary readiness (`cloudinary_configured`, `max_file_size_mb`, `max_files_per_upload`, `url_expiry_seconds`, `allowed_extensions`).

### Upload (Signed Direct Flow — Preferred)

#### `POST /api/v1/documents/upload/initiate`
Validates filename, size, MIME, and optional `file_header_base64` magic bytes, creates a `pending_upload` MongoDB record with backend-generated `public_id` (`smartmail-documents/workspace_<workspace_id>/<document_id>`), and returns short-lived signed Cloudinary upload parameters (`type="authenticated"`, determined `resource_type="image"|"raw"`).

#### `POST /api/v1/documents/upload/complete`
Verifies Cloudinary upload HMAC signature (`verify_api_response_signature`), validates Admin API resource metadata (`asset_id`, `bytes`, `type == "authenticated"`), fetches the initial header bytes to confirm file signature, promotes document status to `available`, and records `document_uploaded` activity. Duplicate completion returns `409 Conflict`.

### Upload (Backend-Mediated Streaming)

#### `POST /api/v1/documents/upload`
Single-file multipart `file` upload streamed into a bounded `SpooledTemporaryFile`, validated for filename, extension, MIME, magic bytes/OOXML structure, and uploaded to Cloudinary with `type="authenticated"`. Rolls back the Cloudinary asset if MongoDB metadata insertion fails.

#### `POST /api/v1/documents/upload/multiple`
Multi-file multipart `files` upload (`<= MAX_FILES_PER_UPLOAD`) processing each file independently and returning `total_files`, `uploaded_count`, `failed_count`, and per-file `results`.

### Listing & Metadata

#### `GET /api/v1/documents`
Query parameters: `page` (`>=1`), `limit` (`1..50`), `search` (filename substring), `file_type` (`all`, `pdf`, `image`, `document`, `spreadsheet`, `presentation`, or extension), `status` (`all`, `available`, `pending_upload`, `failed`, `rejected`), `sort_by` (`created_at`, `filename`, `file_size`), `sort_order` (`asc`, `desc`). Soft-deleted documents are excluded.

#### `GET /api/v1/documents/{document_id}`
Returns workspace-owned document metadata (`404 Not Found` for non-existent or another user's document).

### Preview & Download

#### `GET /api/v1/documents/{document_id}/preview`
Verifies ownership and `available` status. Returns short-lived signed Cloudinary URL (`private_download_url` with `expires_at`) for images/PDFs, bounded safe UTF-8 `text_content` for `.txt`, or `preview_supported: false` with download instructions for Office/RTF/CSV/encrypted PDFs.

#### `GET /api/v1/documents/{document_id}/download`
- Default (`?stream=false`): Returns JSON metadata (`original_filename`, `mime_type`, short-lived signed `download_url`, `stream_path`, `expires_at`).
- Stream mode (`?stream=true`): Streams bytes from the signed Cloudinary delivery URL with `Content-Disposition: attachment; filename="<sanitized_original_filename>"` and `X-Content-Type-Options: nosniff`.

### Deletion

#### `DELETE /api/v1/documents/{document_id}`
Marks `deletion_pending` first (blocking preview/download/attachments), deletes the Cloudinary asset using stored `(cloudinary_public_id, cloudinary_resource_type, delivery_type="authenticated")`, then soft-deletes MongoDB metadata (`document_status="deleted"`, `is_deleted=true`, `deleted_at`) and records `document_deleted` activity. Retains `deletion_pending` for retry if Cloudinary deletion fails.

### Attachment Validation (Compose Email Integration)

#### `POST /api/v1/documents/attachments/validate`
- **Request**: `{"document_ids": ["id1", "id2"]}`
- **Behavior**: Verifies all IDs exist in `auth.workspace_id`, `is_deleted == false`, and `document_status == "available"`. Rejects pending, failed, rejected, deleted, or foreign workspace documents with `400 Bad Request`.

---

## 5. Email Sending & Delivery Endpoints (Phase 7)

See [`docs/email-sending.md`](email-sending.md) for full error codes, attachment size limits, and provider behavior.

- `POST /api/v1/emails/send` — Validates recipients (`to`, `cc`, `bcc`), sanitizes HTML, verifies workspace ownership of `email_account_id` and `attachments`, streams attachments from Cloudinary, dispatches via Gmail/Outlook/SMTP, records `email_history`, and prevents duplicate submissions (`idempotency_key`). Supports promoting an existing `draft_id`.
- `GET /api/v1/emails/sending-status/{email_id}` — Returns sending status (`queued`, `sending`, `sent`, `failed`) for an authenticated user's record (omits raw `bcc` addresses).
- `GET /api/v1/emails/history?limit=20` — Lists recent outbound sending records for the authenticated workspace.

---

## 6. Email History & Draft Management Endpoints (Phase 8)

- `GET /api/v1/email-history` — Paginated, searchable, filterable (`status`, `provider`, `email_account_id`, `has_attachments`, `date_from`, `date_to`), and sortable (`created_at`, `sent_at`, `updated_at`, `subject`, `status`) workspace email history with summary counts.
- `GET /api/v1/email-history/summary` — Workspace email counts (`total`, `sent`, `draft`, `failed`, `sending`).
- `GET /api/v1/email-history/{email_id}` — Detailed workspace-owned email record including sanitized `body_content`, attachment metadata, and delivery tracking (`bcc` included only on editable drafts).
- `POST /api/v1/email-history/drafts` / `PUT /api/v1/email-history/drafts/{email_id}` — Create or update a workspace-owned draft email.
- `POST /api/v1/email-history/{email_id}/check-delivery` — Refresh delivery tracking status honestly without fabricating recipient delivery.
- `DELETE /api/v1/email-history/{email_id}` — Soft-delete an owned email history or draft record.
