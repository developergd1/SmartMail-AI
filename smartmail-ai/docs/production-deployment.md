# SmartMail AI — Production Deployment, Database Backup & Security Guide (Phase 9)

## 1. Hosting & Build Architecture

SmartMail AI is configured in [`render.yaml`](../render.yaml) as a single Python web service serving the FastAPI backend and the prebuilt React/Vite SPA (`frontend/dist`):

- **Render Root Directory**: `smartmail-ai`
- **Python Version**: Pinned via `.python-version` (`3.14`)
- **Frontend Build Command**: `cd frontend && npm ci --include=dev && npm run build`
- **Backend Dependency Install**: `cd backend && pip install -r requirements.txt`
- **Production Start Command**: `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'`
- **Health & Readiness Probes**:
  - `GET /health` and `GET /api/v1/health` — Liveness probe (process online)
  - `GET /ready` and `GET /api/v1/health/ready` — Readiness probe (verifies MongoDB connectivity without exposing connection strings or secrets)

---

## 2. Production Environment Variables Checklist

Never commit `.env` files. Set these values in your secret manager / Render Environment dashboard:

| Variable | Requirement |
| --- | --- |
| `APP_ENV` | `production` |
| `APP_DEBUG` | `false` |
| `ENABLE_API_DOCS` | `false` (disables `/docs`, `/redoc`, `/openapi.json` in production) |
| `COOKIE_SECURE` | `true` (HTTPS only) |
| `COOKIE_SAMESITE` | `lax` |
| `MONGODB_URL` | MongoDB Atlas SRV URI with SCRAM auth & TLS (`mongodb+srv://...`) |
| `JWT_SECRET_KEY` | High-entropy random 48+ byte secret (`generateValue: true` on Render) |
| `EMAIL_CREDENTIAL_ENCRYPTION_KEY` | 32-byte urlsafe base64 AES-256-GCM key |
| `ALLOWED_HOSTS` | Comma-separated production domain(s), e.g. `smartmail.yourdomain.com` |
| `CORS_ORIGINS` | Exact HTTPS frontend origin(s), never `*` with credentials |
| `SUPER_ADMIN_EMAIL` / `SUPER_ADMIN_PASSWORD` | Strong unique credentials for the single Global Super Admin |
| `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` | Private `authenticated` document storage credentials |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google OAuth Web client with production `https://.../api/v1/email-accounts/gmail/callback` redirect URI |
| `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET` | Azure App Registration with production `https://.../api/v1/email-accounts/outlook/callback` redirect URI |
| `GOOGLE_API_KEY` | Backend-only Gemini API key (never exposed in `VITE_*`) |

---

## 3. MongoDB Production Readiness, Backup & Restore

### Security & Indexing
- Enforce MongoDB SCRAM-SHA-256 authentication with least-privilege database user (`readWrite` on `smartmail_ai` only).
- Restrict MongoDB Atlas **Network Access** strictly to deployment egress IPs (or VPC peering / PrivateLink).
- Startup `ensure_indexes()` creates all required unique, workspace-scoped, TTL (`refresh_sessions`, `password_resets`, `oauth_states`), and partial unique (`email_history.idempotency_key`) indexes idempotently.

### Backup Procedure (`mongodump`)
Take scheduled compressed backups before releases or daily via Atlas Continuous Backup / cron:
```bash
mongodump \
  --uri="$MONGODB_URL" \
  --db="smartmail_ai" \
  --gzip \
  --archive="backups/smartmail_ai_$(date -u +%Y%m%dT%H%M%SZ).archive.gz"
```

### Restore Procedure (`mongorestore`)
1. Stop write traffic (maintenance mode or scale service to 0).
2. Restore to a staging or recovery database first to verify integrity:
```bash
mongorestore \
  --uri="$MONGODB_URL" \
  --gzip \
  --archive="backups/smartmail_ai_YYYYMMDDTHHMMSSZ.archive.gz" \
  --nsFrom="smartmail_ai.*" \
  --nsTo="smartmail_ai_restore_check.*"
```
3. Only apply `--drop` against production after verifying document counts and indexes.

### Data Retention & Account Deletion Policy
- Calling `POST /api/v1/users/me/delete-account` requires current password reauthentication and `"DELETE"` confirmation (blocked for Platform Super Admin):
  1. Revokes all active `refresh_sessions`.
  2. Disconnects all `email_accounts` and wipes `encrypted_access_token`, `encrypted_refresh_token`, and `encrypted_smtp_password`.
  3. Marks `email_history` and `documents` metadata `is_deleted=true` (`deleted_at` recorded).
  4. Suspends the workspace and anonymizes `users` PII (`email`, `full_name`, `phone_number`).
- Temporary OAuth states, password reset tokens, and refresh sessions expire automatically via MongoDB TTL indexes (`expireAfterSeconds=0`).

---

## 4. Rollback Instructions

1. In Render / hosting dashboard, select the previous healthy deployment and trigger **Rollback**.
2. If a database index or config change caused issues, keep existing collections intact (all Phase 1–9 schema additions are backwards-compatible) and restore prior environment variable values.
3. Verify `GET /health` returns `200` and `GET /ready` returns `200` (`"connected": true`).
