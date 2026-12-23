"""Pydantic schemas for authenticated user profile and password updates."""

from datetime import datetime
from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.security import validate_password_strength
from app.models.enums import AccountStatus, AccountType


class UserProfileResponse(BaseModel):
    """User's own profile information (never exposes password_hash)."""

    id: str
    full_name: str
    email: str
    account_type: AccountType
    workspace_id: str
    company_name: str | None = None
    status: AccountStatus
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None


class UserProfileUpdateRequest(BaseModel):
    """Permitted personal fields only (immutable IDs, account_type, and status are ignored)."""

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    company_name: str | None = Field(default=None, max_length=120)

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
