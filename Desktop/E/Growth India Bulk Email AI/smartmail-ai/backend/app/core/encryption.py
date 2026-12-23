"""Authenticated AES-256-GCM encryption for email provider tokens and SMTP passwords."""

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings


class CredentialEncryptionError(RuntimeError):
    """Raised when credential encryption/decryption configuration or payload is invalid."""


def _decode_aes256_key(raw_key: str) -> bytes:
    """Decode a 32-byte encryption key from urlsafe-base64 or hex."""
    cleaned = raw_key.strip()
    if not cleaned:
        raise CredentialEncryptionError(
            "EMAIL_CREDENTIAL_ENCRYPTION_KEY is not configured."
        )

    # Support 64-char hex keys.
    if len(cleaned) == 64:
        try:
            key = bytes.fromhex(cleaned)
            if len(key) == 32:
                return key
        except ValueError:
            pass

    # Support standard or urlsafe base64 (with or without '=' padding).
    padded = cleaned + "=" * (-len(cleaned) % 4)
    try:
        key = base64.urlsafe_b64decode(padded.encode("ascii"))
    except (ValueError, binascii.Error) as exc:
        raise CredentialEncryptionError(
            "Invalid EMAIL_CREDENTIAL_ENCRYPTION_KEY encoding."
        ) from exc

    if len(key) != 32:
        raise CredentialEncryptionError(
            "EMAIL_CREDENTIAL_ENCRYPTION_KEY must decode to exactly 32 bytes for AES-256-GCM."
        )
    return key


def _get_key_ring() -> tuple[str, dict[str, bytes]]:
    """Build active key version and keyring supporting versioned key rotation."""
    settings = get_settings()
    active_version = settings.email_credential_key_version
    active_key = _decode_aes256_key(settings.email_credential_encryption_key)
    ring: dict[str, bytes] = {active_version: active_key}

    if settings.email_credential_previous_keys:
        for entry in settings.email_credential_previous_keys.split(","):
            if ":" not in entry:
                continue
            ver, val = entry.split(":", 1)
            ver = ver.strip()
            val = val.strip()
            if ver and val:
                ring[ver] = _decode_aes256_key(val)

    return active_version, ring


def encrypt_credential(
    plaintext: str,
    *,
    workspace_id: str,
    provider: str,
) -> str:
    """Encrypt a sensitive token or password with AES-256-GCM bound to workspace & provider AAD."""
    if not plaintext:
        raise ValueError("Cannot encrypt empty credential.")

    version, ring = _get_key_ring()
    aesgcm = AESGCM(ring[version])
    nonce = os.urandom(12)
    aad = f"{workspace_id}:{provider}".encode("utf-8")
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad)

    nonce_b64 = base64.urlsafe_b64encode(nonce).decode("ascii")
    ct_b64 = base64.urlsafe_b64encode(ciphertext).decode("ascii")
    return f"{version}:{nonce_b64}:{ct_b64}"


def decrypt_credential(
    encrypted_payload: str,
    *,
    workspace_id: str,
    provider: str,
) -> str:
    """Decrypt and authenticate an AES-256-GCM credential payload."""
    try:
        version, nonce_b64, ct_b64 = encrypted_payload.split(":", 2)
    except ValueError as exc:
        raise CredentialEncryptionError("Malformed encrypted credential format.") from exc

    _, ring = _get_key_ring()
    key = ring.get(version)
    if key is None:
        raise CredentialEncryptionError(
            f"Encryption key version '{version}' is not available."
        )

    try:
        nonce = base64.urlsafe_b64decode(nonce_b64.encode("ascii"))
        ciphertext = base64.urlsafe_b64decode(ct_b64.encode("ascii"))
        aad = f"{workspace_id}:{provider}".encode("utf-8")
        plaintext_bytes = AESGCM(key).decrypt(nonce, ciphertext, aad)
        return plaintext_bytes.decode("utf-8")
    except (ValueError, InvalidTag) as exc:
        raise CredentialEncryptionError(
            "Failed to decrypt or authenticate stored credential."
        ) from exc
