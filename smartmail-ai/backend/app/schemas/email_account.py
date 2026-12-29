"""Pydantic schemas for email account integrations (Gmail, Outlook, SMTP)."""

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import (
    EmailAccountStatus,
    EmailProvider,
    SmtpEncryptionType,
)


class OAuthConnectResponse(BaseModel):
    """Authorization URL payload returned to initiate provider OAuth flow."""

    provider: EmailProvider
    authorization_url: str


class SmtpTestRequest(BaseModel):
    """Payload to validate custom SMTP connectivity without saving or sending email."""

    display_name: str | None = Field(default=None, max_length=120)
    email_address: EmailStr
    smtp_host: str = Field(..., min_length=2, max_length=255)
    smtp_port: int = Field(..., ge=1, le=65535)
    smtp_username: str = Field(..., min_length=1, max_length=255)
    smtp_password: str = Field(..., min_length=1, max_length=512)
    smtp_encryption: SmtpEncryptionType = SmtpEncryptionType.STARTTLS

    @field_validator("smtp_host", "smtp_username")
    @classmethod
    def clean_host_or_user(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or any(ch in cleaned for ch in ("\r", "\n", "\x00")):
            raise ValueError("Invalid SMTP configuration value.")
        return cleaned

    @field_validator("smtp_host")
    @classmethod
    def validate_host_no_spaces(cls, value: str) -> str:
        if " " in value or "://" in value:
            raise ValueError("SMTP host must be a valid hostname or IP without scheme or spaces.")
        return value


class SmtpConnectRequest(SmtpTestRequest):
    """Payload to verify and save an encrypted custom SMTP account."""

    display_name: str = Field(..., min_length=1, max_length=120)

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Account display name cannot be blank.")
        return cleaned


class SmtpTestResponse(BaseModel):
    """Result of an SMTP handshake and authentication verification."""

    success: bool
    message: str
    smtp_host: str
    smtp_port: int
    smtp_encryption: SmtpEncryptionType


class EmailAccountResponse(BaseModel):
    """Safe account metadata returned to clients (never exposes encrypted or raw secrets)."""

    id: str
    workspace_id: str
    owner_user_id: str
    provider: EmailProvider
    email_address: str
    display_name: str
    account_status: EmailAccountStatus
    is_default: bool = False
    scopes: list[str] = Field(default_factory=list)
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_encryption: SmtpEncryptionType | None = None
    smtp_username: str | None = None
    connected_at: datetime | None = None
    last_validated_at: datetime | None = None
    last_error_code: str | None = None
    created_at: datetime
    updated_at: datetime


class EmailAccountListResponse(BaseModel):
    """Envelope listing workspace-owned email accounts."""

    success: bool = True
    data: list[EmailAccountResponse] = Field(default_factory=list)


class EmailAccountDetailResponse(BaseModel):
    """Envelope for a single email account."""

    success: bool = True
    data: EmailAccountResponse


class EmailAccountActionResponse(BaseModel):
    """Envelope returned on connect, validate, or disconnect operations."""

    success: bool = True
    message: str
    data: EmailAccountResponse
