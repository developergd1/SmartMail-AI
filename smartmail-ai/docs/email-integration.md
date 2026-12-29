# SmartMail AI — Email Account Integration (Phase 4)

## Overview

Phase 4 adds workspace-isolated email account connections for **Gmail** (Google OAuth 2.0 + PKCE), **Outlook** (Microsoft OAuth 2.0 + PKCE via Microsoft Graph), and **Custom SMTP** (`SSL/TLS` and `STARTTLS`). Each registered user workspace can connect multiple accounts across any combination of providers.

> **Scope Boundary**: Phase 4 handles account identity verification, secure credential storage, token refresh, and connection lifecycle only. Outbound email sending, mailbox/IMAP sync, AI email drafting, and document attachments belong to later phases.

---

## Supported Providers & Workflows

### 1. Gmail (Google OAuth 2.0 + PKCE)
1. Authenticated client requests `GET /api/v1/email-accounts/gmail/connect`.
2. Backend verifies Google OAuth configuration, creates a high-entropy `state` + S256 PKCE `(code_verifier, code_challenge)` pair, stores only `SHA-256(state)` and metadata in `oauth_states` (`10`-minute expiry), and returns the Google `authorization_url` (`access_type=offline`, `prompt=consent`).
3. User authorizes SmartMail AI on Google's consent screen.
4. Google redirects to `GOOGLE_REDIRECT_URI` (`/api/v1/email-accounts/gmail/callback`).
5. Backend atomically consumes the `oauth_states` record (`find_one_and_delete`), checks expiration and redirect URI equality, exchanges `code` + `code_verifier`, retrieves verified user identity (`openidconnect.googleapis.com/v1/userinfo`), encrypts tokens via AES-256-GCM, and saves/updates the workspace's `email_accounts` record (preserving any pre-existing refresh token if Google omits a new one during reauthorization).

### 2. Outlook (Microsoft OAuth 2.0 + PKCE + Graph)
1. Authenticated client requests `GET /api/v1/email-accounts/outlook/connect`.
2. Backend stores hashed `state` + PKCE `code_verifier` in `oauth_states` and builds Microsoft v2.0 `authorize` URL under configured `MICROSOFT_TENANT_ID` (defaults to `common` for multi-organization + personal MSA support).
3. Callback exchanges authorization code and fetches identity from Microsoft Graph `GET /v1.0/me` (`mail` or `userPrincipalName` + `displayName`).
4. Encrypted tokens and account metadata are bound strictly to the initiating `workspace_id` and `owner_user_id`.

### 3. Custom SMTP (Outbound Handshake Verification)
1. User enters display name, email address, SMTP host, port, username, password/app password, and encryption mode (`ssl_tls` typically port `465`, or `starttls` typically port `587`).
2. `POST /api/v1/email-accounts/smtp/test` establishes an `SMTP_SSL` or `SMTP` + `STARTTLS` TLS connection, sends `EHLO`, verifies credentials via `login()`, and closes the connection immediately. **No email is ever sent.**
3. `POST /api/v1/email-accounts/smtp/connect` re-runs verification, encrypts the SMTP password with AES-256-GCM, and persists the account record.

---

## Connection Status Lifecycle

`EmailAccountStatus` supports five states:

| Status | Meaning |
| --- | --- |
| `connected` | Verified credentials/tokens stored and ready for workspace operations. |
| `disconnected` | User explicitly disconnected the account; stored encrypted credentials have been permanently wiped. |
| `expired` | Stored access token is expired and has not yet been refreshed. |
| `reconnect_required` | Refresh failed (`invalid_grant` / revoked access) or ciphertext cannot be decrypted; user must reauthorize. |
| `connection_failed` | Last SMTP or validation handshake failed (host unreachable, TLS error, timeout, or bad auth). |

---

## On-Demand Token Refresh & Concurrency

Because background workers (Celery/Redis) belong to a later phase, `TokenManagerService` performs token refreshes **on demand** whenever an access token is missing or within `120` seconds of `token_expires_at`:

- Acquires an in-process per-account `Lock` (`_account_locks[account_id]`) and re-reads the latest account state from MongoDB so concurrent validation/sending callers do not issue duplicate refresh requests or overwrite rotated tokens.
- Updates encrypted `encrypted_access_token`, `token_expires_at`, and preserves `encrypted_refresh_token` if the OAuth provider returns `refresh_token=None`.
- If the provider responds with `invalid_grant` / `invalid_token` / `interaction_required`, marks the account `reconnect_required` and records a sanitized security audit event.

---

## Disconnection & Revocation

When a user executes `DELETE /api/v1/email-accounts/{account_id}`:

1. Workspace ownership (`workspace_id == auth.workspace_id`) is enforced first.
2. For Gmail accounts, the backend sends a best-effort POST to `https://oauth2.googleapis.com/revoke` (without logging tokens). If remote revocation fails or the provider is Outlook/SMTP, local disconnection still proceeds immediately.
3. Locally, `account_status` is set to `disconnected` and `encrypted_access_token`, `encrypted_refresh_token`, `encrypted_smtp_password`, and `token_expires_at` are cleared (`$unset` / `None`), making the record permanently unusable until explicitly reconnected.
4. `dashboard_repository` filters out `disconnected` accounts so active dashboard counts and lists remain synchronized.

---

## Common Connection Errors & Troubleshooting

| Code / Symptom | Cause | Resolution |
| --- | --- | --- |
| `503` on `/gmail/connect` or `/outlook/connect` | Missing provider `CLIENT_ID` / `CLIENT_SECRET` in `backend/.env` | Configure Google/Microsoft OAuth credentials per `docs/oauth-setup.md`. |
| `oauth_state_invalid` | Expired (>10 min), tampered, or already-used OAuth `state` parameter | Restart connection flow from **Settings → Email Accounts**. |
| `access_denied` | User cancelled or declined permissions on provider consent screen | Retry and approve the requested scopes. |
| `smtp_auth_failed` | Invalid username/password or provider requires an App Password | Generate a provider App Password (e.g., Google/Microsoft MFA) or verify credentials. |
| `smtp_tls_failed` | Port/encryption mismatch (e.g., `SSL/TLS` on port `587` or `STARTTLS` on port `465`) | Pair `465` with `SSL/TLS` or `587` with `STARTTLS`. |
| `smtp_host_unreachable` / `smtp_timeout` | Invalid SMTP hostname, blocked outbound port, or wrong firewall rules | Verify DNS hostname and outbound connectivity to port `465` or `587`. |
| `CredentialEncryptionError` | Missing or invalid `EMAIL_CREDENTIAL_ENCRYPTION_KEY` | Ensure a valid 32-byte base64url or 64-char hex key is set in `backend/.env`. |
