# SmartMail AI — Document Management System (Phase 5)

## Overview

Phase 5 introduces workspace-isolated document storage combining **Cloudinary** (binary asset storage and signed delivery) and **MongoDB** (document metadata, lifecycle state, search/filter/pagination).

---

## Architecture & Data Separation

- **MongoDB (`documents` collection)**: Stores `workspace_id`, `owner_user_id`, sanitized `original_filename`, `file_extension`, server-canonical `mime_type`, `file_size`, `cloudinary_asset_id`, `cloudinary_public_id`, `cloudinary_resource_type` (`image` | `raw`), `cloudinary_delivery_type` (`authenticated`), `document_status`, `upload_status`, `is_deleted`, and timestamps. Binary file bytes and permanent public URLs are **never** stored in MongoDB.
- **Cloudinary Storage**: Assets are stored strictly under `smartmail-documents/workspace_<workspace_id>/<document_id>` (plus `.<ext>` for `raw` assets) with `type="authenticated"`.

---

## Resource Type Classification

| Extensions | Cloudinary `resource_type` | Preview Support |
| --- | --- | --- |
| `jpg`, `jpeg`, `png`, `webp` | `image` | Inline image via signed URL |
| Standard `pdf` | `image` | Inline PDF via signed URL |
| Encrypted / password-protected `pdf` | `raw` | Download only (`preview_supported: false`) |
| `txt` | `raw` | Bounded safe plain `<pre>` text preview |
| `doc`, `docx`, `xls`, `xlsx`, `ppt`, `pptx`, `rtf`, `csv` | `raw` | Download only (`preview_supported: false`) |

The backend persists the exact `cloudinary_resource_type` returned during upload and uses that stored attribute for every preview, download, and deletion call.

---

## Upload Architecture

1. **Signed Direct Upload (Frontend UI Default)**:
   - Frontend reads the first 8 KB of each file and calls `POST /api/v1/documents/upload/initiate`.
   - Backend validates filename, extension, MIME, size (`<= MAX_FILE_SIZE_MB`), and header magic bytes, saves a `pending_upload` record, and returns signed Cloudinary upload parameters (`type="authenticated"`, generated `public_id`).
   - Browser uploads directly to Cloudinary via XHR (reporting real `0..100%` progress; max 3 concurrent uploads).
   - Frontend calls `POST /api/v1/documents/upload/complete`; backend verifies Cloudinary's HMAC response signature, checks Admin API resource metadata, inspects header magic bytes from storage, and promotes the record to `available` (or rejects & deletes invalid assets).
2. **Backend-Mediated Streaming Upload**:
   - `POST /api/v1/documents/upload` and `/upload/multiple` stream multipart files into a bounded `SpooledTemporaryFile`, run full signature/OOXML inspection before uploading to Cloudinary, and roll back the Cloudinary asset if MongoDB persistence fails.

---

## Document Lifecycle States

`pending_upload` -> `uploading` -> `available` | `failed` | `rejected` -> `deletion_pending` -> `deleted`

Only documents with `document_status == "available"` and `is_deleted == false` can be previewed, downloaded, or validated for email attachments.

---

## Compose Email Attachment Integration

- `/compose` includes an **Attach Document** workflow powered by `AttachmentSelectorModal`.
- Users can search, filter, select multiple `available` documents, and validate selection through `POST /api/v1/documents/attachments/validate`.
- Actual email transmission and attachment sending remain deferred to **Phase 7**.

---

## Known Limitations

- **Malware / Antivirus Scanning**: No external AV/CDR scanner (e.g., ClamAV) is integrated in Phase 5. Validation relies on strict allowlists, MIME verification, binary magic bytes, ZIP/OOXML structure validation, and rejection of executables, scripts, HTML, and SVG.
- **Office Document Previews**: `doc`, `docx`, `xls`, `xlsx`, `ppt`, `pptx`, `rtf`, and `csv` files are safely downloaded rather than rendered inline in the browser.
- **Live Cloudinary Account Verification**: Automated tests use mocked Cloudinary responses while `CLOUDINARY_API_SECRET` is omitted from source control. Real upload/preview/download/delete verification requires setting your local `CLOUDINARY_API_SECRET` in `backend/.env`.
