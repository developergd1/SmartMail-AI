"""Pydantic schemas for workspace-scoped dashboard endpoints."""

from datetime import datetime
from pydantic import BaseModel, Field


class StatMetric(BaseModel):
    """Represents a single dashboard metric with explicit availability state."""

    value: int | None = None
    available: bool


class DashboardStatistics(BaseModel):
    """Dashboard email and workspace resource statistics."""

    total_emails_sent: StatMetric
    total_emails_received: StatMetric
    total_drafts: StatMetric
    connected_accounts: StatMetric
    stored_documents: StatMetric | None = None


class DashboardOverviewData(BaseModel):
    """Overview payload containing workspace statistics."""

    workspace_id: str
    statistics: DashboardStatistics


class DashboardOverviewResponse(BaseModel):
    """Structured overview response envelope."""

    success: bool = True
    data: DashboardOverviewData


class ConnectedAccountItem(BaseModel):
    """Safe connected email account summary (never includes OAuth tokens or secrets)."""

    id: str
    provider: str
    email_address: str
    display_name: str
    connection_status: str


class ConnectedAccountsResponse(BaseModel):
    """Response envelope for workspace connected email accounts."""

    success: bool = True
    data: list[ConnectedAccountItem] = Field(default_factory=list)


class ActivityItem(BaseModel):
    """Single workspace activity entry."""

    id: str
    activity_type: str
    description: str
    created_at: datetime


class RecentActivityData(BaseModel):
    """Paginated activity list for the workspace."""

    items: list[ActivityItem] = Field(default_factory=list)
    total: int = 0
    limit: int = 10
    offset: int = 0


class RecentActivityResponse(BaseModel):
    """Response envelope for workspace recent activity."""

    success: bool = True
    data: RecentActivityData
