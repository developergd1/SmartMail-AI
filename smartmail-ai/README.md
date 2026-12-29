# SmartMail AI

SmartMail AI is an AI-powered email workspace SaaS platform by **Growth India** featuring one global Platform Super Admin, independent user workspaces, a real-data-driven dashboard, multi-provider email account integration, and private workspace document management.

> **Current Stage:** Phase 8 — Complete Email History Module (building on Phases 1–5, Step 6 Prompt Engineering, and Phase 7 Email Sending & Delivery).

---

## Technology Stack

### Frontend

- **React 18** + **TypeScript**
- **Vite**
- **Tailwind CSS** + **Shadcn UI** primitives
- **React Router**
- **Lucide React**
- **Vitest** + **React Testing Library** (testing)

### Backend

- **Python 3** + **FastAPI**
- **Pydantic**
- **Uvicorn**
- **PyJWT** + **Argon2id (`argon2-cffi`)**
- **Cryptography (`AESGCM`)** + **HTTPX**
- **Cloudinary Python SDK (`cloudinary`)** + **`python-multipart`**

### Database & Storage

- **MongoDB** (local or MongoDB Atlas) + **PyMongo** (users, workspaces, sessions, email accounts, activity logs, document metadata)
- **Cloudinary** (`type="authenticated"`, workspace-prefixed folders)

---

## Prerequisites

- **Node.js** `>= 20.x` and `npm`
- **Python** `>= 3.11`
- **MongoDB** (Atlas cluster or local `mongod` instance)
- **Cloudinary Account** (`CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`)

---

## Environment Variables

Create local `.env` files from the provided `.env.example` templates (never commit `.env` or real secrets).

### Frontend (`frontend/.env`)

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

### Backend (`backend/.env`)

See [`backend/.env.example`](backend/.env.example) for MongoDB (`MONGODB_URL` / `MONGODB_URI`), JWT/cookie settings, `SUPER_ADMIN_*` bootstrap credentials, Google/Microsoft OAuth credentials, `EMAIL_CREDENTIAL_ENCRYPTION_KEY`, and Phase 5 Cloudinary settings:

```env
CLOUDINARY_CLOUD_NAME=sw5xd9qk
CLOUDINARY_API_KEY=396376183427136
CLOUDINARY_API_SECRET=<your-cloudinary-api-secret>
MAX_FILE_SIZE_MB=25
MAX_FILES_PER_UPLOAD=10
DOCUMENT_URL_EXPIRY_SECONDS=300
```

> Never place `CLOUDINARY_API_SECRET` in frontend `VITE_*` variables.

---

## Installation & Running Locally

### 1. Backend Setup & Tests

```bash
cd smartmail-ai/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Start the FastAPI development server:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Run all backend tests (Phases 1–5):

```bash
pytest -v
```

### 2. Frontend Setup, Tests & Build

```bash
cd smartmail-ai/frontend
npm install
npm run dev
```

Run frontend automated tests:

```bash
npm test
```

Verify TypeScript and production bundle:

```bash
npm run build
```

---

## Implemented Capabilities (Phases 1–5)

- **Landing & Auth (Phases 1–2)**: WebGL/Canvas hero, registration with independent `workspace_id`, Argon2id hashing, in-memory JWT + rotating `HttpOnly` refresh cookies, forgot/reset password, profile management, and Super Admin console.
- **Dashboard (Phase 3)**: Browser-locale welcome banner, Quick Compose button, availability-aware statistic cards (`Not available yet` for unimplemented Phases 7/8 email counts; real counts for connected accounts & stored workspace documents), and paginated workspace activity.
- **Email Account Integration (Phase 4 — `/settings`)**: Gmail OAuth 2.0 + PKCE, Outlook OAuth 2.0 + PKCE, Custom SMTP (`SSL/TLS` / `STARTTLS`), AES-256-GCM encryption, on-demand refresh, and disconnect.
- **Document Management (Phase 5 — `/documents` & `/compose`)**:
  - **Private Cloudinary Storage**: Enforces `type="authenticated"` under `smartmail-documents/workspace_<workspace_id>/<document_id>`, separating `image` (JPG/PNG/WEBP/standard PDF) and `raw` (DOC/DOCX/XLS/XLSX/PPT/PPTX/CSV/TXT/RTF and encrypted PDFs).
  - **Uploads**: Signed direct Cloudinary uploads (`initiate` + `complete` with HMAC signature & asset verification) plus bounded streaming backend upload endpoints, multi-file drag-and-drop queue with progress and retry.
  - **Strict Validation**: Extension, MIME, magic-byte file signature, OOXML/ZIP structure check, size (`<= MAX_FILE_SIZE_MB`), filename sanitization, and executable/script/HTML/SVG rejection.
  - **Listing, Preview, Download, Deletion & Attachments**: Server-side search, file type/status filter, sorting, pagination, short-lived signed preview/download URLs (`private_download_url`), streaming `Content-Disposition` downloads with sanitized original filenames, retry-safe Cloudinary + MongoDB deletion, and Compose Email attachment validation (`POST /api/v1/documents/attachments/validate`).
- **AI Prompt Infrastructure (Step 6)**: Reusable LangChain + Gemini prompt templates (`system_prompt`, `email_generation`, `email_rewrite`, `tone_conversion`, `language_conversion`) with Pydantic input validation and prompt-injection delimiters.
- **Email Sending & Delivery (Phase 7 — `/compose`)**:
  - **Multi-Provider Dispatch**: Provider-independent `EmailSendingService` sending via **Gmail API**, **Microsoft Graph (`sendMail`)**, and **Custom SMTP (TLS/STARTTLS)**.
  - **Security & Reliability**: Workspace-owned account & Cloudinary attachment verification, recipient deduplication (`To > CC > BCC` privacy), header-injection defense, allowlist HTML sanitization, provider attachment limits, idempotency keys, sending status tracking (`GET /api/v1/emails/sending-status/{email_id}`), and Compose UI with confirmation modal & AI draft transfer.
- **Email History & Draft Management (Phase 8 — `/history`)**:
  - **Full History Dashboard**: Workspace-isolated summary cards (Total, Sent, Drafts, Failed), search across subject/recipients/sender/preview, filtering by status/provider/account/date, sorting, and pagination (`GET /api/v1/email-history`).
  - **Detail View & Draft Workflow**: Safe HTML preview (`sandbox=""`), attachment download links, delivery status inspection, Save/Update Draft in `/compose`, and Edit Draft in Compose (`POST/PUT /api/v1/email-history/drafts`, `DELETE /api/v1/email-history/{email_id}`).

---

## Documentation

- [System Architecture](docs/architecture.md)
- [API Documentation](docs/api-documentation.md)
- [Authentication & Super Admin Bootstrap](docs/authentication.md)
- [Workspace Isolation Architecture](docs/multi-tenant-architecture.md)
- [Email Account Integration](docs/email-integration.md)
- [Email Sending & Delivery](docs/email-sending.md)
- [OAuth & Encryption Setup Guide](docs/oauth-setup.md)
- [Production Deployment & Backup Guide](docs/production-deployment.md)
- [Document Management System](docs/document-management.md)
- [Cloudinary Setup Guide](docs/cloudinary-setup.md)
- [Security Architecture](docs/security.md)

database run command: cd smartmail-ai/backend source .venv/bin/activate uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
