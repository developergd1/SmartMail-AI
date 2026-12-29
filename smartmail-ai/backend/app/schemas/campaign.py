"""Pydantic schemas for SmartMail AI Bulk Email Campaign Manager."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings
from app.models.enums import (
    CampaignErrorCategory,
    CampaignJobStatus,
    CampaignRecipientStatus,
    CampaignRecipientValidationStatus,
    CampaignSendingMode,
    CampaignStatus,
    CampaignType,
    DeliveryStatus,
    EmailBodyType,
    EmailProvider,
    SuppressionReason,
)


class CampaignError(Exception):
    """Domain error with HTTP status and normalized machine code for campaign operations."""

    def __init__(self, message: str, *, status_code: int = 400, error_code: str = "CAMPAIGN_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


class DetectedColumnMapping(BaseModel):
    """Auto-detected spreadsheet column mappings."""

    email: str | None = None
    name: str | None = None
    company: str | None = None
    designation: str | None = None


class SpreadsheetImportData(BaseModel):
    """Metadata and preview rows returned after parsing an uploaded CSV/XLSX/XLS file."""

    import_id: str
    filename: str
    file_format: Literal["csv", "xlsx", "xls"]
    sheet_names: list[str] = Field(default_factory=list)
    selected_sheets: list[str] = Field(default_factory=list)
    headers: list[str] = Field(default_factory=list)
    detected_mapping: DetectedColumnMapping
    mapping_uncertain: bool = False
    available_placeholders: list[str] = Field(default_factory=list)
    total_rows: int = 0
    sample_rows: list[dict[str, str]] = Field(default_factory=list)


class SpreadsheetImportResponse(BaseModel):
    success: bool = True
    message: str
    data: SpreadsheetImportData


class CampaignSheetSwitchRequest(BaseModel):
    """Re-read a previously uploaded multi-sheet workbook with selected sheet(s)."""

    import_id: str = Field(..., min_length=1, max_length=120)
    selected_sheets: list[str] = Field(..., min_length=1, max_length=25)


class CampaignImportRecipientsRequest(BaseModel):
    """Apply confirmed column mappings from a parsed import batch into a campaign."""

    import_id: str = Field(..., min_length=1, max_length=120)
    selected_sheets: list[str] = Field(default_factory=list)
    email_column: str = Field(..., min_length=1, max_length=120)
    name_column: str | None = Field(default=None, max_length=120)
    company_column: str | None = Field(default=None, max_length=120)
    designation_column: str | None = Field(default=None, max_length=120)
    custom_columns: dict[str, str] = Field(default_factory=dict)
    exclude_duplicates: bool = True
    replace_existing: bool = True


class CampaignCreateRequest(BaseModel):
    """Create a bulk email campaign draft."""

    campaign_name: str = Field(..., min_length=2, max_length=150)
    sender_account_id: str | None = Field(default=None, max_length=120)
    subject_template: str = Field(default="", max_length=300)
    body_template: str = Field(default="", max_length=200000)
    body_format: EmailBodyType = EmailBodyType.TEXT
    attachment_ids: list[str] = Field(default_factory=list)
    campaign_type: CampaignType = CampaignType.MARKETING
    sending_mode: CampaignSendingMode = CampaignSendingMode.INDIVIDUAL
    unsubscribe_enabled: bool = True
    batch_size: int = Field(default=20, ge=1, le=50)
    rate_per_minute: int = Field(default=30, ge=1, le=120)
    scheduled_at: datetime | None = None
    permission_confirmed: bool = False

    @field_validator("campaign_name")
    @classmethod
    def clean_campaign_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Campaign name must be at least 2 characters.")
        if any(ch in cleaned for ch in ("\r", "\n", "\x00")):
            raise ValueError("Campaign name contains invalid characters.")
        return cleaned

    @field_validator("subject_template")
    @classmethod
    def validate_subject(cls, value: str) -> str:
        if any(ch in value for ch in ("\r", "\n", "\x00")):
            raise ValueError("Subject contains invalid header control characters.")
        return value.strip()

    @field_validator("attachment_ids")
    @classmethod
    def dedupe_attachments(cls, value: list[str]) -> list[str]:
        unique = list(dict.fromkeys(item.strip() for item in value if item and item.strip()))
        max_att = get_settings().email_max_attachments
        if len(unique) > max_att:
            raise ValueError(f"At most {max_att} attachments are allowed per campaign.")
        return unique


class CampaignUpdateRequest(BaseModel):
    """Partial update for a campaign draft or paused campaign."""

    campaign_name: str | None = Field(default=None, min_length=2, max_length=150)
    sender_account_id: str | None = Field(default=None, max_length=120)
    subject_template: str | None = Field(default=None, max_length=300)
    body_template: str | None = Field(default=None, max_length=200000)
    body_format: EmailBodyType | None = None
    attachment_ids: list[str] | None = None
    campaign_type: CampaignType | None = None
    sending_mode: CampaignSendingMode | None = None
    unsubscribe_enabled: bool | None = None
    batch_size: int | None = Field(default=None, ge=1, le=50)
    rate_per_minute: int | None = Field(default=None, ge=1, le=120)
    scheduled_at: datetime | None = None
    permission_confirmed: bool | None = None

    @field_validator("campaign_name")
    @classmethod
    def clean_campaign_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Campaign name must be at least 2 characters.")
        if any(ch in cleaned for ch in ("\r", "\n", "\x00")):
            raise ValueError("Campaign name contains invalid characters.")
        return cleaned

    @field_validator("subject_template")
    @classmethod
    def validate_subject(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if any(ch in value for ch in ("\r", "\n", "\x00")):
            raise ValueError("Subject contains invalid header control characters.")
        return value.strip()


class ManualRecipientRequest(BaseModel):
    """Manually add a single recipient into an unstarted campaign."""

    email: str = Field(..., min_length=3, max_length=320)
    name: str | None = Field(default=None, max_length=150)
    company: str | None = Field(default=None, max_length=150)
    designation: str | None = Field(default=None, max_length=150)
    custom_fields: dict[str, str] = Field(default_factory=dict)


class BulkRecipientActionRequest(BaseModel):
    """Select, deselect, or remove specific recipients in an editable campaign."""

    recipient_ids: list[str] = Field(..., min_length=1, max_length=1000)
    action: Literal["select", "deselect", "remove"]


class CampaignSendConfirmRequest(BaseModel):
    """Explicit confirmation required before launching bulk campaign delivery."""

    confirmed: Literal[True]
    permission_confirmed: Literal[True]
    scheduled_at: datetime | None = None


class CampaignValidationWarning(BaseModel):
    code: str
    severity: Literal["warning", "error"]
    message: str


class CampaignValidationSummary(BaseModel):
    total_rows: int = 0
    valid_emails: int = 0
    invalid_emails: int = 0
    duplicate_emails: int = 0
    missing_email: int = 0
    suppressed_emails: int = 0
    selected_count: int = 0
    unresolved_placeholders: list[str] = Field(default_factory=list)
    warnings: list[CampaignValidationWarning] = Field(default_factory=list)
    ready_to_send: bool = False


class CampaignValidationResponse(BaseModel):
    success: bool = True
    data: CampaignValidationSummary


class CampaignRecipientItem(BaseModel):
    """Serialized campaign recipient record for preview, management, and reporting."""

    id: str
    campaign_id: str
    row_number: int
    raw_email: str | None = None
    normalized_email: str
    name: str | None = None
    company: str | None = None
    designation: str | None = None
    recipient_data: dict[str, str] = Field(default_factory=dict)
    validation_status: CampaignRecipientValidationStatus
    validation_reason: str | None = None
    selected: bool = True
    status: CampaignRecipientStatus
    delivery_status: DeliveryStatus = DeliveryStatus.UNKNOWN
    attempt_count: int = 0
    provider_message_id: str | None = None
    error_category: CampaignErrorCategory | None = None
    error_message: str | None = None
    last_attempt_at: datetime | None = None
    sent_at: datetime | None = None
    personalized_subject: str | None = None
    personalized_body_preview: str | None = None


class CampaignRecipientPage(BaseModel):
    items: list[CampaignRecipientItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    limit: int = 20
    total_pages: int = 1


class CampaignRecipientsResponse(BaseModel):
    success: bool = True
    data: CampaignRecipientPage


class CampaignPreviewItem(BaseModel):
    recipient_id: str
    recipient_email: str
    recipient_name: str | None = None
    rendered_subject: str
    rendered_body: str
    body_format: EmailBodyType
    unresolved_placeholders: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)


class CampaignPreviewData(BaseModel):
    campaign_id: str
    sending_mode: CampaignSendingMode = CampaignSendingMode.INDIVIDUAL
    total_valid_selected: int
    index: int
    recipient: CampaignPreviewItem | None = None
    available_placeholders: list[str] = Field(default_factory=list)
    unresolved_placeholders: list[str] = Field(default_factory=list)
    warnings: list[CampaignValidationWarning] = Field(default_factory=list)


class CampaignPreviewResponse(BaseModel):
    success: bool = True
    data: CampaignPreviewData


class CampaignItem(BaseModel):
    """Campaign metadata & live summary counts."""

    id: str
    workspace_id: str
    owner_user_id: str
    campaign_name: str
    sender_account_id: str | None = None
    sender_email: str | None = None
    sender_provider: EmailProvider | None = None
    subject_template: str = ""
    body_template: str = ""
    body_format: EmailBodyType = EmailBodyType.TEXT
    attachment_ids: list[str] = Field(default_factory=list)
    campaign_type: CampaignType = CampaignType.MARKETING
    sending_mode: CampaignSendingMode = CampaignSendingMode.INDIVIDUAL
    unsubscribe_enabled: bool = True
    permission_confirmed: bool = False
    batch_size: int = 20
    rate_per_minute: int = 30
    status: CampaignStatus
    available_placeholders: list[str] = Field(default_factory=list)
    total_recipients: int = 0
    valid_recipients: int = 0
    invalid_recipients: int = 0
    duplicate_recipients: int = 0
    missing_email_count: int = 0
    suppressed_count: int = 0
    selected_recipients: int = 0
    sent_count: int = 0
    failed_count: int = 0
    pending_count: int = 0
    bounced_count: int = 0
    skipped_count: int = 0
    progress_percentage: float = 0.0
    pause_reason: str | None = None
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CampaignDashboardStats(BaseModel):
    total_campaigns: int = 0
    draft_campaigns: int = 0
    active_campaigns: int = 0
    completed_campaigns: int = 0
    failed_campaigns: int = 0
    total_recipients: int = 0
    total_sent: int = 0
    total_failed: int = 0


class CampaignListData(BaseModel):
    items: list[CampaignItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    limit: int = 10
    total_pages: int = 1
    stats: CampaignDashboardStats


class CampaignListResponse(BaseModel):
    success: bool = True
    data: CampaignListData


class CampaignSingleResponse(BaseModel):
    success: bool = True
    message: str = "OK"
    data: CampaignItem


class CampaignImportApplyData(BaseModel):
    campaign: CampaignItem
    validation: CampaignValidationSummary


class CampaignImportApplyResponse(BaseModel):
    success: bool = True
    message: str
    data: CampaignImportApplyData


class CampaignJobSummary(BaseModel):
    job_id: str
    campaign_id: str
    status: CampaignJobStatus
    processed_count: int = 0
    total_count: int = 0
    last_error: str | None = None
    last_processed_at: datetime | None = None


class CampaignAnalyticsData(BaseModel):
    campaign: CampaignItem
    job: CampaignJobSummary | None = None
    status_breakdown: dict[str, int] = Field(default_factory=dict)
    error_breakdown: dict[str, int] = Field(default_factory=dict)


class CampaignAnalyticsResponse(BaseModel):
    success: bool = True
    data: CampaignAnalyticsData


class CampaignAIGenerateRequest(BaseModel):
    """Input payload for AI-powered campaign template generation."""

    campaign_purpose: str = Field(..., min_length=3, max_length=600)
    target_audience: str = Field(..., min_length=2, max_length=300)
    product_or_service: str = Field(default="", max_length=400)
    key_points: list[str] = Field(default_factory=list, max_length=15)
    tone: Literal[
        "professional",
        "formal",
        "friendly",
        "casual",
        "persuasive",
        "apologetic",
        "confident",
        "polite",
    ] = "professional"
    language: Literal["English", "Hindi", "Hinglish", "Spanish", "French", "German"] = "English"
    call_to_action: str = Field(default="", max_length=300)
    available_placeholders: list[str] = Field(default_factory=list, max_length=40)


class CampaignAIGenerateData(BaseModel):
    subject: str
    body: str
    alternative_subjects: list[str] = Field(default_factory=list)
    used_placeholders: list[str] = Field(default_factory=list)
    model: str


class CampaignAIGenerateResponse(BaseModel):
    success: bool = True
    data: CampaignAIGenerateData


class SuppressionEntryItem(BaseModel):
    id: str
    email: str
    reason: SuppressionReason
    source: str
    campaign_id: str | None = None
    created_at: datetime


class SuppressionListResponse(BaseModel):
    success: bool = True
    data: list[SuppressionEntryItem] = Field(default_factory=list)


class SuppressionCreateRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    reason: SuppressionReason = SuppressionReason.MANUAL
