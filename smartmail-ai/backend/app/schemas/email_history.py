"""Pydantic schemas for Phase 8 Email History, Drafts, Detail View, and Delivery Tracking."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings
from app.models.enums import (
    DeliveryStatus,
    EmailBodyType,
    EmailProvider,
    EmailSendStatus,
)


class EmailAttachmentDetail(BaseModel):
    """Non-secret attachment metadata retained on an email history record."""

    document_id: str
    filename: str
    mime_type: str
    size: int
    storage_provider: str = "cloudinary"


class EmailDeliveryInfo(BaseModel):
    """Honest provider delivery tracking metadata."""

    status: DeliveryStatus = DeliveryStatus.UNKNOWN
    last_checked_at: datetime | None = None
    delivered_at: datetime | None = None
    bounced_at: datetime | None = None
    failure_reason: str | None = None


class EmailHistorySummaryCounts(BaseModel):
    """Aggregated email history counts for the authenticated workspace."""

    total: int = 0
    sent: int = 0
    draft: int = 0
    failed: int = 0
    sending: int = 0


class EmailHistoryListItem(BaseModel):
    """Summary item for paginated email history listings."""

    email_id: str
    email_account_id: str | None = None
    provider: EmailProvider | None = None
    sender_email: str | None = None
    sender_display_name: str | None = None
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    bcc_count: int = 0
    subject: str
    body_preview: str
    body_type: EmailBodyType = EmailBodyType.TEXT
    attachment_count: int = 0
    attachments: list[EmailAttachmentDetail] = Field(default_factory=list)
    provider_message_id: str | None = None
    status: EmailSendStatus
    delivery: EmailDeliveryInfo
    source: str = "compose"
    campaign_id: str | None = None
    campaign_name: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
    sent_at: datetime | None = None


class EmailHistoryDetailItem(EmailHistoryListItem):
    """Detailed view for an authenticated workspace email record."""

    body_content: str = ""
    # Populated only for editable drafts owned by the sender; never exposed on sent records.
    bcc: list[str] | None = None


class EmailHistoryPagination(BaseModel):
    """Paginated email history payload with summary counts."""

    items: list[EmailHistoryListItem] = Field(default_factory=list)
    total: int
    page: int
    limit: int
    total_pages: int
    counts: EmailHistorySummaryCounts


class EmailHistoryListResponse(BaseModel):
    """Envelope returned by GET /api/v1/email-history."""

    success: bool = True
    data: EmailHistoryPagination


class EmailHistoryDetailResponse(BaseModel):
    """Envelope returned by GET /api/v1/email-history/{email_id}."""

    success: bool = True
    data: EmailHistoryDetailItem


class EmailHistorySummaryResponse(BaseModel):
    """Envelope returned by GET /api/v1/email-history/summary."""

    success: bool = True
    data: EmailHistorySummaryCounts


class EmailHistoryDeleteResponse(BaseModel):
    """Envelope returned on deleting an email history/draft record."""

    success: bool = True
    message: str


class DraftSaveRequest(BaseModel):
    """Request payload to create or update a workspace-owned email draft."""

    email_account_id: str | None = Field(default=None, max_length=120)
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    bcc: list[str] = Field(default_factory=list)
    subject: str = Field(default="")
    body: str = Field(default="")
    body_type: EmailBodyType = EmailBodyType.TEXT
    attachments: list[str] = Field(default_factory=list)

    @field_validator("email_account_id")
    @classmethod
    def clean_account_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, value: str) -> str:
        if any(ch in value for ch in ("\r", "\n", "\x00")):
            raise ValueError("Subject contains invalid header control characters.")
        cleaned = value.strip()
        max_len = get_settings().email_max_subject_length
        if len(cleaned) > max_len:
            raise ValueError(f"Subject must not exceed {max_len} characters.")
        return cleaned

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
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
            raise ValueError(f"You can attach at most {max_count} documents per draft.")
        return unique_ids


class DraftSaveResponse(BaseModel):
    """Envelope returned when saving or updating a draft."""

    success: bool = True
    message: str
    data: EmailHistoryDetailItem
