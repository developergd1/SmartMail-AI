"""Pydantic schemas for Platform Super Admin endpoints."""

from datetime import datetime
from pydantic import BaseModel, Field

from app.models.enums import AccountStatus, AccountType, ApprovalStatus


class AdminUserResponse(BaseModel):
    """Safe platform-level user summary (never exposes password hashes or tokens)."""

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
    approved_by: str | None = None
    approval_note: str | None = None
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None


class AdminUserStatusUpdateRequest(BaseModel):
    """Super Admin request to activate or deactivate a user account."""

    status: AccountStatus


class AdminUserApprovalUpdateRequest(BaseModel):
    """Super Admin request to approve, reject, or reset a user's access approval."""

    approval_status: ApprovalStatus
    note: str | None = Field(default=None, max_length=500)


class AdminActivityItem(BaseModel):
    """Non-sensitive user activity entry visible to Platform Super Admin."""

    id: str
    user_id: str | None = None
    user_full_name: str
    user_email: str
    workspace_id: str
    activity_type: str
    description: str
    created_at: datetime


class AdminActivityFeedResponse(BaseModel):
    """Paginated platform-wide user activity feed for Super Admin."""

    items: list[AdminActivityItem]
    total: int
    limit: int
    offset: int


class AdminUserWorkspaceStats(BaseModel):
    """High-level resource usage counts for a user's workspace (metadata only)."""

    emails_sent_count: int = 0
    drafts_count: int = 0
    documents_count: int = 0
    connected_accounts_count: int = 0
    ai_conversations_count: int = 0
    total_activities: int = 0


class AdminUserActivitySummaryResponse(BaseModel):
    """Detailed activity timeline and workspace usage summary for one user."""

    user: AdminUserResponse
    stats: AdminUserWorkspaceStats
    items: list[AdminActivityItem]
    total: int
    limit: int
    offset: int
