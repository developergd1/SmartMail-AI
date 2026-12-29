"""Pydantic schemas and structured error definitions for Phase 7 email sending."""

from datetime import datetime
from typing import Literal

from fastapi import status
from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings
from app.models.enums import EmailBodyType, EmailProvider, EmailSendStatus


class EmailSendingError(Exception):
    """Structured, non-sensitive error raised during email validation or delivery."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "EMAIL_SEND_FAILED",
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.retry_after_seconds = retry_after_seconds


class EmailSendRequest(BaseModel):
    """Validated outbound email composition request."""

    email_account_id: str = Field(..., min_length=1, max_length=120)
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    bcc: list[str] = Field(default_factory=list)
    subject: str = Field(..., min_length=1)
    body: str = Field(..., min_length=1)
    body_type: EmailBodyType = EmailBodyType.TEXT
    attachments: list[str] = Field(default_factory=list)
    send_individually: bool = False
    idempotency_key: str | None = Field(default=None, max_length=128)
    draft_id: str | None = Field(default=None, max_length=120)
    scheduled_at: datetime | None = None

    @field_validator("email_account_id")
    @classmethod
    def validate_account_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Connected email account ID is required.")
        return cleaned

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, value: str) -> str:
        if any(ch in value for ch in ("\r", "\n", "\x00")):
            raise ValueError("Subject contains invalid header control characters.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Subject cannot be empty.")
        max_len = get_settings().email_max_subject_length
        if len(cleaned) > max_len:
            raise ValueError(f"Subject must not exceed {max_len} characters.")
        return cleaned

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Email body cannot be empty.")
        max_len = get_settings().email_max_body_length
        if len(value) > max_len:
            raise ValueError(f"Email body must not exceed {max_len} characters.")
        return value

    @field_validator("attachments")
    @classmethod
    def clean_attachments(cls, value: list[str]) -> list[str]:
        unique_ids = list(dict.fromkeys(item.strip() for item in value if item and item.strip()))
        max_count = get_settings().email_max_attachments
        if len(unique_ids) > max_count:
            raise ValueError(f"You can attach at most {max_count} documents per email.")
        return unique_ids

    @field_validator("idempotency_key", "draft_id")
    @classmethod
    def clean_idempotency_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class EmailSendData(BaseModel):
    """Normalized confirmation payload returned after provider accepts an email."""

    email_id: str
    provider_message_id: str | None = None
    email_account_id: str
    provider: EmailProvider
    status: EmailSendStatus
    recipient_count: int
    scheduled_at: datetime | None = None
    sent_at: datetime | None = None


class EmailSendResponse(BaseModel):
    """Envelope returned by POST /api/v1/emails/send."""

    success: bool = True
    message: str
    data: EmailSendData


class EmailSendingStatusData(BaseModel):
    """Workspace-scoped sending record returned to the authenticated sender (omits BCC list)."""

    email_id: str
    email_account_id: str
    provider: EmailProvider
    to: list[str]
    cc: list[str]
    bcc_count: int = 0
    subject: str
    body_preview: str
    attachment_ids: list[str] = Field(default_factory=list)
    provider_message_id: str | None = None
    status: EmailSendStatus
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    scheduled_at: datetime | None = None
    sent_at: datetime | None = None


class EmailSendingStatusResponse(BaseModel):
    """Envelope returned by GET /api/v1/emails/sending-status/{email_id}."""

    success: bool = True
    data: EmailSendingStatusData


class EmailHistoryListResponse(BaseModel):
    """Envelope listing workspace email sending records."""

    success: bool = True
    data: list[EmailSendingStatusData] = Field(default_factory=list)


class BulkEmailJobStatusData(BaseModel):
    """Status snapshot for a multi-batch bulk email dispatch job (up to 25,000 recipients)."""

    job_id: str
    email_account_id: str
    provider: EmailProvider
    subject: str
    status: Literal["queued", "processing", "completed", "partially_failed", "failed"]
    total_recipients: int
    recipients_sent: int
    recipients_failed: int
    total_batches: int
    batches_completed: int
    batch_size: int
    last_error: str | None = None
    failed_recipients: list[str] = Field(default_factory=list)
    created_at: datetime
    scheduled_at: datetime | None = None
    completed_at: datetime | None = None


class BulkEmailSendResponse(BaseModel):
    """Envelope returned by POST /api/v1/emails/send-bulk and GET /api/v1/emails/bulk-status/{job_id}."""

    success: bool = True
    message: str
    data: BulkEmailJobStatusData
