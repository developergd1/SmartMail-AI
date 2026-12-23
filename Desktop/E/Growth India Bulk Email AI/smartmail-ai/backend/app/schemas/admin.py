"""Pydantic schemas for Platform Super Admin endpoints."""

from datetime import datetime
from pydantic import BaseModel

from app.models.enums import AccountStatus, AccountType


class AdminUserResponse(BaseModel):
    """Safe platform-level user summary (never exposes password hashes or tokens)."""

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


class AdminUserStatusUpdateRequest(BaseModel):
    """Super Admin request to activate or deactivate a user account."""

    status: AccountStatus
