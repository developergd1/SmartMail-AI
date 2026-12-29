# SmartMail AI — Architecture (Phases 1–5)

## Overview

SmartMail AI is an AI-powered email workspace SaaS platform with **one global Platform Super Admin** and **independent customer accounts**, where each registered user owns an isolated workspace.

- **Phase 1**: Core frontend/backend foundations, dark design system, landing page, MongoDB connectivity, and health checks.
- **Phase 2**: Public registration, independent workspace provisioning, Argon2id password security, short-lived in-memory JWT access tokens, rotating `HttpOnly` refresh cookies, user profile & password recovery, and minimal Platform Super Admin account control.
- **Phase 3**: Workspace-isolated dashboard backend (`/api/v1/dashboard/*`) and responsive SaaS dashboard UI with availability-aware statistics, connected email accounts panel, paginated recent activity, Quick Compose navigation, collapsible sidebar, and mobile drawer.
- **Phase 4**: Multi-provider email account integration supporting **Gmail OAuth 2.0 + PKCE**, **Outlook OAuth 2.0 + PKCE** (Microsoft Graph), and **Custom SMTP** (`SSL/TLS` and `STARTTLS`), AES-256-GCM credential encryption, on-demand OAuth token refresh with per-account locking, validation, and disconnect/revocation.
- **Phase 5**: Workspace-isolated Document Management System backed by **Cloudinary** (`type="authenticated"`, separate `image` and `raw` resource types) and **MongoDB** (`documents` collection), signed upload/delivery URLs, strict file-signature validation, document preview/download/deletion, Dashboard stored document counts, and Compose Email attachment validation.

---

## Frontend Architecture

Location: `smartmail-ai/frontend/src/`

- **`layouts/DashboardLayout.tsx`**: Collapsible desktop sidebar (`Dashboard`, `AI Assistant`, `Compose Email`, `Documents`, `Email History`, `Settings`, `Platform Users`), responsive mobile drawer, and top navigation bar.
- **`services/dashboard.service.ts` & `pages/dashboard/DashboardPage.tsx`**: Real workspace metrics including connected accounts, live `stored_documents` count, unavailable Phase 7/8 counters, and real `activity_logs` events (`email_account_connected`, `document_uploaded`, `document_deleted`).
- **`services/emailAccount.service.ts` & `pages/settings/SettingsPage.tsx`**: **Settings → Email Accounts** (`ProviderCards`, `SmtpConnectionForm`, `ConnectedEmailAccountsList`).
- **`services/document.service.ts` & `pages/documents/DocumentsPage.tsx`**:
  - `DocumentUploadPanel.tsx`: Drag-and-drop & multi-file picker using bounded concurrency (`3`), per-file progress via XHR direct Cloudinary uploads, independent failure/retry handling, and summary counters.
  - `DocumentPreviewModal.tsx`: Signed image/PDF preview, bounded UTF-8 `<pre>` text preview, and download fallback guidance for Office/RTF/CSV/encrypted PDFs.
  - `DeleteDocumentDialog.tsx`: Deletion confirmation modal triggering Cloudinary + MongoDB lifecycle cleanup.
- **`components/documents/AttachmentSelectorModal.tsx` & `pages/compose/ComposePage.tsx`**: Browse/search/filter `available` workspace documents, attach multiple verified items via `POST /api/v1/documents/attachments/validate`, remove selected attachments before sending (actual transmission deferred to Phase 7).

---

## Backend Architecture

Location: `smartmail-ai/backend/app/`

- **`utils/file_validation.py` & `services/document_validation_service.py`**: Filename sanitization, allowlist enforcement (`pdf`, `doc`, `docx`, `txt`, `rtf`, `xls`, `xlsx`, `csv`, `ppt`, `pptx`, `jpg`, `jpeg`, `png`, `webp`), MIME checks, binary magic-byte inspection, ZIP/OOXML structure validation, encrypted-PDF (`raw`) detection, and rejection of executables, scripts, HTML, and SVG.
- **`services/cloudinary_storage_service.py`**: Official Cloudinary Python SDK configuration, signed direct upload parameters (`api_sign_request`), backend upload streaming, upload response HMAC verification (`verify_api_response_signature`) + Admin API `resource` inspection, short-lived `private_download_url` signed URLs (`expires_at`), and asset deletion (`uploader.destroy`).
- **`repositories/document_repository.py`**: Extends `WorkspaceScopedRepository` to enforce `workspace_id` on every insert, paginated listing/search/filter/sort query, status transition, soft-delete, and attachment batch validation.
- **`services/document_service.py` & `api/routes/documents.py`**: Orchestrates upload lifecycle (`pending_upload -> available / rejected`), deletion lifecycle (`deletion_pending -> deleted`), bounded `SpooledTemporaryFile` streaming, signed preview/download + sanitized `Content-Disposition` proxy streaming, real activity logging, and security auditing.

---

## Database Collections & Indexes

- `users`, `workspaces`, `refresh_sessions`, `password_resets` (Phase 2)
- `email_accounts`, `oauth_states`, `activity_logs` (Phases 3–4)
- `documents` (Phase 5):
  - `idx_documents_workspace_id` (`workspace_id`)
  - `idx_documents_owner_user_id` (`owner_user_id`)
  - `idx_documents_created_at` (`created_at` descending)
  - `idx_documents_status` (`document_status`)
  - `idx_documents_is_deleted` (`is_deleted`)
  - `idx_documents_workspace_active_status_created` (`workspace_id`, `is_deleted`, `document_status`, `created_at` descending)
  - `idx_documents_workspace_active_ext` (`workspace_id`, `is_deleted`, `file_extension`)
