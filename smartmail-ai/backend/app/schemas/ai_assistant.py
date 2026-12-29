"""Pydantic request/response schemas and strict input validation for AI prompts."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.config import get_settings
from app.models.enums import EmailBodyType


class EmailTone(StrEnum):
    """Supported email tones across generation, rewriting, and tone conversion."""

    PROFESSIONAL = "professional"
    FORMAL = "formal"
    FRIENDLY = "friendly"
    CASUAL = "casual"
    PERSUASIVE = "persuasive"
    APOLOGETIC = "apologetic"
    CONFIDENT = "confident"
    POLITE = "polite"


SUPPORTED_LANGUAGES: tuple[str, ...] = (
    "English",
    "Hindi",
    "Hinglish",
    "Spanish",
    "French",
    "German",
)

_CANONICAL_LANGUAGES: dict[str, str] = {
    lang.lower(): lang for lang in SUPPORTED_LANGUAGES
}


def normalize_tone(value: EmailTone | str) -> EmailTone:
    """Validate and normalize a tone name case-insensitively."""
    if isinstance(value, EmailTone):
        return value
    cleaned = str(value).strip().lower()
    try:
        return EmailTone(cleaned)
    except ValueError as exc:
        allowed = ", ".join(t.value for t in EmailTone)
        raise ValueError(f"Unsupported tone '{value}'. Supported tones: {allowed}.") from exc


def normalize_language(value: str) -> str:
    """Validate and normalize a supported target language case-insensitively."""
    cleaned = str(value).strip()
    if not cleaned:
        raise ValueError("Target language cannot be empty.")
    canonical = _CANONICAL_LANGUAGES.get(cleaned.lower())
    if canonical is None:
        allowed = ", ".join(SUPPORTED_LANGUAGES)
        raise ValueError(
            f"Unsupported language '{value}'. Supported languages: {allowed}."
        )
    return canonical


def _require_non_empty(value: str, field_label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} cannot be empty.")
    return cleaned


def _validate_max_length(value: str, max_len: int, field_label: str) -> str:
    if len(value) > max_len:
        raise ValueError(f"{field_label} must not exceed {max_len} characters.")
    return value


def _clean_optional(value: str | None, max_len: int, field_label: str) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return _validate_max_length(cleaned, max_len, field_label)


class EmailGenerationRequest(BaseModel):
    """Validated input payload for generating a new email draft."""

    model_config = ConfigDict(populate_by_name=True)

    email_purpose: str = Field(
        ...,
        validation_alias=AliasChoices("email_purpose", "purpose"),
        min_length=1,
    )
    recipient: str = Field(..., min_length=1, max_length=200)
    key_points: list[str] = Field(..., min_length=1, max_length=20)
    tone: EmailTone = EmailTone.PROFESSIONAL
    language: str = "English"
    additional_instructions: str | None = None

    @field_validator("email_purpose")
    @classmethod
    def validate_email_purpose(cls, value: str) -> str:
        cleaned = _require_non_empty(value, "email_purpose")
        return _validate_max_length(
            cleaned, get_settings().ai_max_instructions_length, "email_purpose"
        )

    @field_validator("recipient")
    @classmethod
    def validate_recipient(cls, value: str) -> str:
        return _require_non_empty(value, "recipient")

    @field_validator("key_points")
    @classmethod
    def validate_key_points(cls, points: list[str]) -> list[str]:
        cleaned_points = [item.strip() for item in points if item and item.strip()]
        if not cleaned_points:
            raise ValueError("key_points must contain at least one non-empty item.")
        for item in cleaned_points:
            if len(item) > 500:
                raise ValueError("Each item in key_points must not exceed 500 characters.")
        return cleaned_points

    @field_validator("tone", mode="before")
    @classmethod
    def validate_tone(cls, value: EmailTone | str) -> EmailTone:
        return normalize_tone(value)

    @field_validator("language", mode="before")
    @classmethod
    def validate_language(cls, value: str) -> str:
        return normalize_language(value)

    @field_validator("additional_instructions")
    @classmethod
    def validate_additional_instructions(cls, value: str | None) -> str | None:
        return _clean_optional(
            value,
            get_settings().ai_max_instructions_length,
            "additional_instructions",
        )


class EmailGenerationResponse(BaseModel):
    """Structured output returned by the email generation prompt."""

    subject: str
    body: str
    tone: EmailTone
    language: str


class EmailRewriteRequest(BaseModel):
    """Validated input payload for rewriting and improving an existing email."""

    existing_email: str = Field(..., min_length=1)
    improvement_instruction: str = Field(..., min_length=1)
    tone: EmailTone = EmailTone.PROFESSIONAL
    language: str = "English"

    @field_validator("existing_email")
    @classmethod
    def validate_existing_email(cls, value: str) -> str:
        cleaned = _require_non_empty(value, "existing_email")
        return _validate_max_length(
            cleaned, get_settings().ai_max_email_length, "existing_email"
        )

    @field_validator("improvement_instruction")
    @classmethod
    def validate_improvement_instruction(cls, value: str) -> str:
        cleaned = _require_non_empty(value, "improvement_instruction")
        return _validate_max_length(
            cleaned,
            get_settings().ai_max_instructions_length,
            "improvement_instruction",
        )

    @field_validator("tone", mode="before")
    @classmethod
    def validate_tone(cls, value: EmailTone | str) -> EmailTone:
        return normalize_tone(value)

    @field_validator("language", mode="before")
    @classmethod
    def validate_language(cls, value: str) -> str:
        return normalize_language(value)


class ToneConversionRequest(BaseModel):
    """Validated input payload for converting an email to a target tone."""

    existing_email: str = Field(..., min_length=1)
    target_tone: EmailTone
    additional_instructions: str | None = None

    @field_validator("existing_email")
    @classmethod
    def validate_existing_email(cls, value: str) -> str:
        cleaned = _require_non_empty(value, "existing_email")
        return _validate_max_length(
            cleaned, get_settings().ai_max_email_length, "existing_email"
        )

    @field_validator("target_tone", mode="before")
    @classmethod
    def validate_target_tone(cls, value: EmailTone | str) -> EmailTone:
        return normalize_tone(value)

    @field_validator("additional_instructions")
    @classmethod
    def validate_additional_instructions(cls, value: str | None) -> str | None:
        return _clean_optional(
            value,
            get_settings().ai_max_instructions_length,
            "additional_instructions",
        )


class LanguageConversionRequest(BaseModel):
    """Validated input payload for translating/localizing an email."""

    existing_email: str = Field(..., min_length=1)
    target_language: str
    additional_instructions: str | None = None

    @field_validator("existing_email")
    @classmethod
    def validate_existing_email(cls, value: str) -> str:
        cleaned = _require_non_empty(value, "existing_email")
        return _validate_max_length(
            cleaned, get_settings().ai_max_email_length, "existing_email"
        )

    @field_validator("target_language", mode="before")
    @classmethod
    def validate_target_language(cls, value: str) -> str:
        return normalize_language(value)

    @field_validator("additional_instructions")
    @classmethod
    def validate_additional_instructions(cls, value: str | None) -> str | None:
        return _clean_optional(
            value,
            get_settings().ai_max_instructions_length,
            "additional_instructions",
        )


class AiGenerateApiRequest(BaseModel):
    """API request payload for AI Email Assistant generation (supports prompt or structured fields)."""

    model_config = ConfigDict(populate_by_name=True)

    prompt: str | None = Field(default=None, max_length=15000)
    email_purpose: str | None = Field(
        default=None,
        validation_alias=AliasChoices("email_purpose", "purpose"),
    )
    recipient: str | None = Field(default=None, max_length=200)
    key_points: list[str] = Field(default_factory=list, max_length=20)
    tone: EmailTone = EmailTone.PROFESSIONAL
    language: str = "English"
    additional_instructions: str | None = None
    body_format: EmailBodyType = EmailBodyType.TEXT
    conversation_id: str | None = Field(default=None, max_length=120)

    @field_validator("prompt", "email_purpose", "recipient", "additional_instructions")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("key_points")
    @classmethod
    def validate_key_points(cls, points: list[str]) -> list[str]:
        cleaned = [item.strip() for item in points if item and item.strip()]
        for item in cleaned:
            if len(item) > 2000:
                raise ValueError("Each item in key_points must not exceed 2000 characters.")
        return cleaned

    @field_validator("tone", mode="before")
    @classmethod
    def validate_tone(cls, value: EmailTone | str) -> EmailTone:
        return normalize_tone(value)

    @field_validator("language", mode="before")
    @classmethod
    def validate_language(cls, value: str) -> str:
        return normalize_language(value)

    @model_validator(mode="after")
    def require_prompt_or_purpose(self) -> "AiGenerateApiRequest":
        settings = get_settings()
        max_prompt_len = settings.ai_max_email_length
        max_instr_len = settings.ai_max_instructions_length
        if not self.prompt and not self.email_purpose:
            raise ValueError("Provide either 'prompt' or 'email_purpose' to generate an email.")
        if self.prompt and len(self.prompt) > max_prompt_len:
            raise ValueError(f"prompt must not exceed {max_prompt_len} characters.")
        if self.email_purpose and len(self.email_purpose) > max_instr_len:
            raise ValueError(f"email_purpose must not exceed {max_instr_len} characters.")
        if self.additional_instructions and len(self.additional_instructions) > max_instr_len:
            raise ValueError(f"additional_instructions must not exceed {max_instr_len} characters.")
        return self


class AiRewriteApiRequest(EmailRewriteRequest):
    """API request payload for rewriting/improving an existing email draft."""

    subject: str | None = Field(default=None, max_length=255)
    body_format: EmailBodyType = EmailBodyType.TEXT
    conversation_id: str | None = Field(default=None, max_length=120)


class AiToneApiRequest(ToneConversionRequest):
    """API request payload for converting an email draft's tone."""

    subject: str | None = Field(default=None, max_length=255)
    body_format: EmailBodyType = EmailBodyType.TEXT
    conversation_id: str | None = Field(default=None, max_length=120)


class AiLanguageApiRequest(LanguageConversionRequest):
    """API request payload for translating/localizing an email draft."""

    subject: str | None = Field(default=None, max_length=255)
    body_format: EmailBodyType = EmailBodyType.TEXT
    conversation_id: str | None = Field(default=None, max_length=120)


class AiEmailDraftData(BaseModel):
    """Generated or refined email draft returned by AI Assistant endpoints."""

    subject: str
    body: str
    body_type: EmailBodyType = EmailBodyType.TEXT
    tone: EmailTone
    language: str
    model: str
    conversation_id: str | None = None
    message_id: str | None = None


class AiAssistantActionResponse(BaseModel):
    """Standard envelope for AI Assistant email generation/transformation calls."""

    success: bool
    message: str
    data: AiEmailDraftData


class AiConversationTurn(BaseModel):
    """Single user or assistant turn inside an AI Assistant email thread."""

    message_id: str
    role: Literal["user", "assistant"]
    action: Literal["generate", "rewrite", "tone", "language"]
    prompt_text: str
    subject: str | None = None
    body: str | None = None
    body_type: EmailBodyType | None = None
    tone: str | None = None
    language: str | None = None
    created_at: datetime


class AiConversationSummary(BaseModel):
    """Compact summary item for listing workspace AI Assistant threads."""

    conversation_id: str
    title: str
    last_subject: str | None = None
    last_body_type: EmailBodyType = EmailBodyType.TEXT
    message_count: int
    created_at: datetime
    updated_at: datetime


class AiConversationDetail(AiConversationSummary):
    """Full conversation detail including all user and assistant email turns."""

    messages: list[AiConversationTurn] = Field(default_factory=list)


class AiConversationListResponse(BaseModel):
    success: bool
    data: list[AiConversationSummary]


class AiConversationDetailResponse(BaseModel):
    success: bool
    data: AiConversationDetail


class ExtractedRecipientItem(BaseModel):
    """Validated recipient extracted from an uploaded CSV or Excel spreadsheet."""

    email: str
    name: str | None = None
    company: str | None = None
    row_number: int
    sheet_name: str | None = None


class ExcludedRecipientItem(BaseModel):
    """Duplicate or invalid entry exposed for manual review and promotion to Valid."""

    raw_value: str
    email: str | None = None
    name: str | None = None
    company: str | None = None
    row_number: int
    sheet_name: str | None = None
    reason: str
    first_seen_row: int | None = None


class AiRecipientExtractData(BaseModel):
    """Extracted and deduplicated recipients ready for manual selection in AI Assistant."""

    filename: str
    file_format: Literal["csv", "xlsx", "xls"]
    total_rows: int
    valid_count: int
    duplicate_count: int
    invalid_count: int
    recipients: list[ExtractedRecipientItem]
    duplicates: list[ExcludedRecipientItem] = Field(default_factory=list)
    invalid_items: list[ExcludedRecipientItem] = Field(default_factory=list)
    invalid_samples: list[str] = Field(default_factory=list)


class AiRecipientExtractResponse(BaseModel):
    success: bool
    message: str
    data: AiRecipientExtractData
