"""MongoDB document models for SmartMail AI Phase 2 collections."""

from datetime import datetime
from pydantic import BaseModel, Field

from app.models.base import WorkspaceScopedModel
from app.models.enums import AccountStatus, AccountType
from app.utils.datetime import utc_now


class UserDocument(WorkspaceScopedModel):
    """MongoDB document model for the `users` collection."""

    id: str = Field(..., alias="_id")
    full_name: str
    email: str
    password_hash: str
    account_type: AccountType = AccountType.USER
    company_name: str | None = None
    status: AccountStatus = AccountStatus.ACTIVE
    last_login_at: datetime | None = None


class WorkspaceDocument(BaseModel):
    """MongoDB document model for the `workspaces` collection."""

    id: str = Field(..., alias="_id")
    owner_user_id: str
    workspace_name: str
    status: AccountStatus = AccountStatus.ACTIVE
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class RefreshSessionDocument(BaseModel):
    """MongoDB document model for the `refresh_sessions` collection."""

    id: str = Field(..., alias="_id")
    user_id: str
    token_hash: str
    remember_me: bool = False
    expires_at: datetime
    revoked_at: datetime | None = None
    replaced_by_session_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    last_used_at: datetime | None = None


class PasswordResetDocument(BaseModel):
    """MongoDB document model for the `password_resets` collection."""

    id: str = Field(..., alias="_id")
    user_id: str
    token_hash: str
    expires_at: datetime
    used_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
