# SmartMail AI — Security Architecture (Phases 2–5)

## 1. Credential Encryption at Rest (Phase 4)

All sensitive third-party email credentials (`encrypted_access_token`, `encrypted_refresh_token`, `encrypted_smtp_password`) are encrypted before persistence in MongoDB using **AES-256-GCM** (`cryptography.hazmat.primitives.ciphers.aead.AESGCM`):

- **Key Size & Randomness**: Requires a 32-byte (256-bit) key decoded from base64url or 64-character hex (`EMAIL_CREDENTIAL_ENCRYPTION_KEY`) and generates a fresh 12-byte cryptographic nonce (`os.urandom(12)`) per encryption call.
- **Payload Format**: `<key_version>:<nonce_b64>:<ciphertext_and_tag_b64>` (e.g., `v1:...`).
- **Workspace + Provider AAD Binding**: Every encryption and decryption binds Additional Authenticated Data (`{workspace_id}:{provider}`) so ciphertext cannot be copied or replayed across workspaces or between provider types.
- **Key Rotation**: Configure `EMAIL_CREDENTIAL_KEY_VERSION=v2`, update `EMAIL_CREDENTIAL_ENCRYPTION_KEY`, and keep previous keys in `EMAIL_CREDENTIAL_PREVIOUS_KEYS=v1:<old-key>`.

---

## 2. OAuth 2.0 + PKCE Security Controls (Phase 4)

- **PKCE (S256)** & single-use hashed `state` (`SHA-256(state)` atomically consumed with `find_one_and_delete`).
- Callback ownership verified from server-stored `oauth_states` (`workspace_id`, `owner_user_id`), never browser query parameters.
- Least-privilege scopes (`gmail.send`, `Mail.Send`, `User.Read`, `openid`, `email`, `profile`, `offline_access`).

---

## 3. Document Storage & Upload Security (Phase 5)

- **Private Authenticated Storage**: Every document uploaded to Cloudinary must use `type="authenticated"` under backend-generated `public_id = smartmail-documents/workspace_<workspace_id>/<document_id>`. Client-supplied public IDs, folders, and delivery types are never trusted.
- **Strict File Validation (`utils/file_validation.py`)**:
  - Sanitizes filenames against path traversal (`..`, `/`, `\`), null bytes, and CRLF header injection (`\r`, `\n`).
  - Enforces extension allowlist, MIME consistency, size limits (`MAX_FILE_SIZE_MB`), and binary magic-byte / ZIP OOXML inspection.
  - Rejects executables (`MZ`, `ELF`, Mach-O, `#!`), scripts, HTML, PHP, SVG, empty files, and extension/content mismatches.
- **Short-Lived Signed Delivery**:
  - Preview and download URLs are generated on demand using `cloudinary.utils.private_download_url` with `type="authenticated"` and `expires_at = now + DOCUMENT_URL_EXPIRY_SECONDS` (default `300s`).
  - Streaming downloads set `Content-Disposition: attachment; filename="<sanitized_original_filename>"` and `X-Content-Type-Options: nosniff`.
  - No permanent public document URLs or Cloudinary API credentials are persisted or returned.
- **Retry-Safe Deletion**: Sets `deletion_pending` first (blocking preview/download/attachments immediately), removes the remote Cloudinary asset by stored `public_id` + `resource_type`, and only soft-deletes MongoDB metadata after Cloudinary confirms deletion.

---

## 4. Workspace Isolation & Audit Hygiene

- `EmailAccountRepository`, `DocumentRepository`, and `DashboardRepository` inherit `WorkspaceScopedRepository`, injecting `{"workspace_id": workspace_id}` derived from verified JWT `AuthContext`.
- Sensitive endpoints (`oauth_connect`, `smtp_test`, `smtp_connect`, `doc_upload_init`, `doc_upload`, `doc_upload_batch`, auth routes) enforce `enforce_rate_limit`.
- Structured audit logs (`log_security_event`) log events, IDs, and error codes without ever logging passwords, JWTs, OAuth tokens, encryption keys, or Cloudinary secrets.
