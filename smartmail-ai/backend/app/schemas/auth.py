"""Pydantic schemas for registration, authentication, and password recovery."""

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.security import validate_password_strength
from app.models.enums import AccountStatus, AccountType, ApprovalStatus


class RegisterRequest(BaseModel):
    """Public registration payload creating a normal user and independent workspace."""

    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)
    company_name: str | None = Field(default=None, max_length=120)

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str) -> str:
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

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_strength(value)

    @model_validator(mode="after")
    def verify_passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm password do not match.")
        return self


class LoginRequest(BaseModel):
    """Request payload for user or Super Admin login."""

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class ForgotPasswordRequest(BaseModel):
    """Request payload to initiate password recovery."""

    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Request payload to complete password recovery."""

    token: str = Field(..., min_length=16, max_length=256)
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


class UserPublic(BaseModel):
    """Safe serialized representation of the authenticated user."""

    id: str
    full_name: str
    email: str
    account_type: AccountType
    workspace_id: str
    company_name: str | None = None
    status: AccountStatus
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    approval_requested_at: datetime | None = None
    approved_at: datetime | None = None
    approval_note: str | None = None
    created_at: datetime
    last_login_at: datetime | None = None


class WorkspacePublic(BaseModel):
    """Safe serialized representation of the user's independent workspace."""

    id: str
    owner_user_id: str
    workspace_name: str
    status: AccountStatus
    created_at: datetime


class AuthResponse(BaseModel):
    """Response returned on successful registration, login, refresh, or /me."""

    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    user: UserPublic
    workspace: WorkspacePublic


class MessageResponse(BaseModel):
    """Generic non-sensitive API status response."""

    message: str
