# SmartMail AI — OAuth & Encryption Setup Guide

This guide explains how to configure **Google OAuth (Gmail)**, **Microsoft OAuth (Outlook)**, **Credential Encryption Keys**, and required environment variables for local development and production.

---

## 1. Encryption Key Configuration (Required)

SmartMail AI encrypts all OAuth tokens and SMTP passwords using **AES-256-GCM** before saving them to MongoDB.

Generate a cryptographically random 32-byte URL-safe base64 key:

```bash
python3 -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Add to `smartmail-ai/backend/.env`:

```env
EMAIL_CREDENTIAL_ENCRYPTION_KEY=<generated-key>
EMAIL_CREDENTIAL_KEY_VERSION=v1
EMAIL_CREDENTIAL_PREVIOUS_KEYS=
```

> **Production**: Store `EMAIL_CREDENTIAL_ENCRYPTION_KEY` and `JWT_SECRET_KEY` in your secret manager (AWS Secrets Manager, GCP Secret Manager, Azure Key Vault, etc.) rather than `.env` files on disk. Never expose backend encryption keys or OAuth client secrets via `VITE_*` frontend variables.

---

## 2. Google Cloud / Gmail OAuth 2.0 Setup

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create or select a project.
2. Enable **Gmail API** (`APIs & Services → Library → Gmail API → Enable`).
3. Configure **OAuth consent screen**:
   - User Type: **External** (or **Internal** for single Google Workspace org).
   - App Name: `SmartMail AI`.
   - Requested Scopes (minimal least-privilege set):
     - `openid` — OpenID Connect subject verification
     - `email` — Verify connected email address
     - `profile` — Retrieve account display name
     - `https://www.googleapis.com/auth/gmail.send` — Authorize future email sending capability without requesting full inbox read (`gmail.readonly` / `mail.google.com`) permissions
   - While in *Testing* publishing status, add test Gmail addresses under **Test users**.
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Web application**
   - Authorized redirect URI (local):
     ```text
     http://localhost:8000/api/v1/email-accounts/gmail/callback
     ```
   - Authorized redirect URI (production):
     ```text
     https://api.yourdomain.com/api/v1/email-accounts/gmail/callback
     ```
5. Copy Client ID & Client Secret into `smartmail-ai/backend/.env`:

```env
GOOGLE_CLIENT_ID=<your-google-client-id>
GOOGLE_CLIENT_SECRET=<your-google-client-secret>
GOOGLE_REDIRECT_URI=http://localhost:8000/api/v1/email-accounts/gmail/callback
```

---

## 3. Microsoft Azure / Outlook OAuth 2.0 Setup

1. Open [Microsoft Entra / Azure Portal](https://portal.azure.com/) → **App registrations → New registration**.
2. Name: `SmartMail AI`.
3. **Supported account types**:
   - Select **Accounts in any organizational directory (Any Microsoft Entra ID tenant - Multitenant) and personal Microsoft accounts (e.g. Skype, Xbox)** so both work/school M365 and personal Outlook/Hotmail users can connect (`MICROSOFT_TENANT_ID=common`).
4. **Redirect URI** (Web platform):
   - Local:
     ```text
     http://localhost:8000/api/v1/email-accounts/outlook/callback
     ```
   - Production:
     ```text
     https://api.yourdomain.com/api/v1/email-accounts/outlook/callback
     ```
5. Under **Certificates & secrets**, create a new **Client secret** and copy its **Value** (not Secret ID).
6. Under **API permissions → Add a permission → Microsoft Graph → Delegated permissions**, grant:
   - `openid` — OpenID identity assertion
   - `profile` — Retrieve user profile
   - `email` — Verify email address
   - `offline_access` — Issue refresh tokens for long-lived session continuity
   - `User.Read` — Call Microsoft Graph `GET /v1.0/me` to confirm identity
   - `Mail.Send` — Authorize future email sending without requesting full mailbox read (`Mail.Read`) permissions
7. Populate `smartmail-ai/backend/.env`:

```env
MICROSOFT_CLIENT_ID=<azure-application-client-id>
MICROSOFT_CLIENT_SECRET=<azure-client-secret-value>
MICROSOFT_TENANT_ID=common
MICROSOFT_REDIRECT_URI=http://localhost:8000/api/v1/email-accounts/outlook/callback
```

---

## 4. Application URLs & CORS

Ensure backend and frontend URLs align so OAuth callback redirects and cookie/CORS policies succeed:

```env
FRONTEND_URL=http://localhost:5173
BACKEND_BASE_URL=http://localhost:8000
FRONTEND_BASE_URL=http://localhost:5173
```

In production:
- Use `https://` for both `BACKEND_BASE_URL` and `FRONTEND_BASE_URL`.
- Set `APP_ENV=production`, `APP_DEBUG=false`, and `COOKIE_SECURE=true`.
- Ensure production redirect URIs match exact `https://` URLs registered in Google Cloud Console and Azure Portal.
