"""Pydantic schemas for authenticated user profile, workspace profile, preferences, and security."""

from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.security import validate_password_strength
from app.models.enums import AccountStatus, AccountType, ApprovalStatus, EmailBodyType

_PHONE_RE = re.compile(r"^[+0-9()\-\s]{5,24}$")


class UserPreferences(BaseModel):
    """Permitted account-level user workflow preferences."""

    email_notifications: bool = True
    send_confirmation_required: bool = True
    default_body_type: EmailBodyType = EmailBodyType.TEXT


class UserProfileResponse(BaseModel):
    """User's own profile information (never exposes password_hash)."""

    id: str
    full_name: str
    email: str
    account_type: AccountType
    workspace_id: str
    company_name: str | None = None
    phone_number: str | None = None
    timezone: str = "UTC"
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    status: AccountStatus
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None


class UserProfileUpdateRequest(BaseModel):
    """Permitted personal fields only (immutable IDs, email, account_type, and status are ignored)."""

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    company_name: str | None = Field(default=None, max_length=120)
    phone_number: str | None = Field(default=None, max_length=32)
    timezone: str | None = Field(default=None, min_length=2, max_length=64)
    preferences: UserPreferences | None = None

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Full name cannot be blank.")
        return cleaned

    @field_validator("company_name")
    @classmethod
    def clean_company_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _PHONE_RE.match(cleaned):
            raise ValueError("Phone number format is invalid.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Timezone cannot be blank.")
        return cleaned


class ChangePasswordRequest(BaseModel):
    """Authenticated user password change payload."""

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return validate_password_strength(value)

    @model_validator(mode="after")
    def verify_passwords_match(self):
        if self.new_password != self.confirm_password:
            raise ValueError("New password and confirm password do not match.")
        return self


class AccountDeleteRequest(BaseModel):
    """Explicit confirmation and password reauthentication payload for account deletion."""

    current_password: str = Field(..., min_length=1, max_length=128)
    confirmation_text: Literal["DELETE"]


class WorkspaceProfileResponse(BaseModel):
    """Workspace profile metadata (isolated single-owner workspace; no org hierarchy)."""

    id: str
    owner_user_id: str
    workspace_name: str
    company_name: str | None = None
    industry: str | None = None
    website: str | None = None
    business_phone: str | None = None
    business_address: str | None = None
    country: str | None = None
    timezone: str = "UTC"
    status: AccountStatus
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: datetime
    updated_at: datetime


class WorkspaceProfileUpdateRequest(BaseModel):
    """Permitted workspace metadata fields (immutable owner_user_id and status excluded)."""

    workspace_name: str | None = Field(default=None, min_length=2, max_length=120)
    company_name: str | None = Field(default=None, max_length=120)
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=255)
    business_phone: str | None = Field(default=None, max_length=32)
    business_address: str | None = Field(default=None, max_length=255)
    country: str | None = Field(default=None, max_length=80)
    timezone: str | None = Field(default=None, min_length=2, max_length=64)

    @field_validator("workspace_name")
    @classmethod
    def validate_workspace_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Workspace name must be at least 2 characters.")
        return cleaned

    @field_validator("company_name", "industry", "business_address", "country")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("website")
    @classmethod
    def validate_website(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not cleaned.lower().startswith(("http://", "https://")):
            raise ValueError("Website URL must start with http:// or https://.")
        return cleaned

    @field_validator("business_phone")
    @classmethod
    def validate_business_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _PHONE_RE.match(cleaned):
            raise ValueError("Business phone number format is invalid.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Timezone cannot be blank.")
        return cleaned
