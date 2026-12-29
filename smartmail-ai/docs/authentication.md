# SmartMail AI — Authentication, Password Recovery & Super Admin Bootstrap

## 1. Account Categories

1. **`super_admin` (One Global Platform Administrator)**:
   - Provisioned exclusively via the controlled bootstrap process (`backend/app/core/bootstrap.py`), never via public signup or role escalation.
   - Startup automatically invokes `bootstrap_super_admin` when `SUPER_ADMIN_EMAIL` and `SUPER_ADMIN_PASSWORD` are configured and no `super_admin` exists yet.
   - Can also be run explicitly via:
     ```bash
     cd smartmail-ai/backend
     .venv/bin/python -m app.core.bootstrap
     ```
2. **`user` (Independent Customer Accounts)**:
   - Created via `POST /api/v1/auth/register` with `Full Name`, `Email`, `Password`, `Confirm Password`, and optional `Company Name`.
   - Every user is assigned `account_type = "user"`, `status = "active"`, and a unique isolated `workspace_id`.

---

## 2. Password Security & JWT Strategy

- **Argon2id Hashing**: `argon2-cffi` (`time_cost=3`, `memory_cost=65536`, `parallelism=4`) with strength enforcement (8–128 chars, upper, lower, digit, special character).
- **Access Tokens**: Short-lived (`15` min default) HS256 JWTs carrying `sub` (`user_id`), `workspace_id`, `account_type`, `sid` (`session_id`), `jti`, `type="access"`, `iat`, `exp`. Stored strictly in React memory (`AuthContext`), never `localStorage`.
- **Refresh Tokens**: 48-byte CSPRNG tokens stored in MongoDB as SHA-256 hashes (`refresh_sessions.token_hash`) and delivered in `HttpOnly`, `SameSite=Lax`, `Secure` (production) cookies scoped to `/api/v1/auth`.
- **Rotation & Reuse Detection**: Each `POST /api/v1/auth/refresh` atomically revokes the used session and issues a new one. Presenting a revoked refresh token immediately revokes all active sessions for that user.

---

## 3. Password Recovery & Change

- **Forgot/Reset Password**: `POST /api/v1/auth/forgot-password` invalidates prior unused reset tokens, stores a SHA-256-hashed single-use token (`30` min TTL), dispatches via `EmailDeliveryProvider` (`DevelopmentEmailDelivery` in dev, `SmtpEmailDelivery` in production), and returns a generic response. `POST /api/v1/auth/reset-password` validates unused/unexpired tokens, updates the Argon2id hash, marks the token used atomically, and revokes all active `refresh_sessions`.
- **Authenticated Password Change**: `POST /api/v1/users/me/change-password` requires the current password and revokes active refresh sessions after updating.

---

## 4. Rate Limiting & Audit Logging

- Sliding-window rate limiting (`app/middleware/rate_limiter.py`) protects `/auth/register`, `/auth/login`, `/auth/forgot-password`, and `/auth/reset-password`, returning `429` with `Retry-After`.
- `app/core/audit.py` logs security events (`auth.register`, `auth.login`, `auth.logout`, `auth.refresh.reuse_detected`, `auth.password_reset.*`, `user.password_changed`, `admin.user.status_changed`, `platform.super_admin.bootstrapped`) without logging passwords, JWTs, or raw tokens.
