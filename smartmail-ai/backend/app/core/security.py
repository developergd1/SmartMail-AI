"""Password hashing, token generation, and JWT utilities."""

from datetime import timedelta
import hashlib
import re
import secrets
from uuid import uuid4

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt
from jwt import InvalidTokenError

from app.core.config import get_settings
from app.models.enums import AccountType, ApprovalStatus
from app.utils.datetime import utc_now

_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def normalize_email(email: str) -> str:
    """Normalize email addresses consistently for lookup and storage."""
    return email.strip().lower()


def validate_password_strength(password: str) -> str:
    """Enforce strong password rules and return password if valid."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must include at least one number.")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError("Password must include at least one special character.")
    return password


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against its stored Argon2id hash."""
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_secure_token() -> str:
    """Generate a cryptographically secure random URL-safe token."""
    return secrets.token_urlsafe(48)


def hash_token(raw_token: str) -> str:
    """Return a SHA-256 hex digest of a raw token for database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: str,
    workspace_id: str,
    account_type: AccountType | str,
    session_id: str,
) -> tuple[str, int]:
    """Create a short-lived signed JWT access token and return (token, expires_in_seconds)."""
    settings = get_settings()
    now = utc_now()
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + expires_delta

    payload = {
        "sub": user_id,
        "workspace_id": workspace_id,
        "account_type": str(account_type),
        "sid": session_id,
        "jti": str(uuid4()),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }

    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return token, int(expires_delta.total_seconds())


def resolve_user_approval_status(user: dict) -> ApprovalStatus:
    """Resolve user's approval status safely (Super Admin is always approved)."""
    if user.get("account_type") == AccountType.SUPER_ADMIN:
        return ApprovalStatus.APPROVED
    raw = user.get("approval_status")
    if isinstance(raw, str):
        try:
            return ApprovalStatus(raw)
        except ValueError:
            return ApprovalStatus.PENDING
    return ApprovalStatus.PENDING


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token strictly."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "workspace_id", "account_type", "sid", "exp", "type"]},
    )
    if payload.get("type") != "access":
        raise InvalidTokenError("Invalid token type.")
    return payload
