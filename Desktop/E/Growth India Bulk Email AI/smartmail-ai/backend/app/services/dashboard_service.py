"""Business logic service for workspace-scoped dashboard data."""

from pymongo.database import Database

from app.repositories.dashboard_repository import DashboardRepository
from app.schemas.dashboard import (
    ActivityItem,
    ConnectedAccountItem,
    ConnectedAccountsResponse,
    DashboardOverviewData,
    DashboardOverviewResponse,
    DashboardStatistics,
    RecentActivityData,
    RecentActivityResponse,
    StatMetric,
)
from app.utils.datetime import ensure_utc


class DashboardService:
    """Coordinates dashboard statistics, connected accounts, and activity for a workspace."""

    def __init__(self, database: Database | None = None) -> None:
        self.repository = DashboardRepository(database)

    def get_overview(self, workspace_id: str) -> DashboardOverviewResponse:
        connected_count = self.repository.count_connected_accounts(workspace_id)
        stored_docs_count = self.repository.count_stored_documents(workspace_id)

        # Phases 7 and 8 handle email sending, drafts, and full mailbox/history metrics.
        statistics = DashboardStatistics(
            total_emails_sent=StatMetric(value=None, available=False),
            total_emails_received=StatMetric(value=None, available=False),
            total_drafts=StatMetric(value=None, available=False),
            connected_accounts=StatMetric(value=connected_count, available=True),
            stored_documents=StatMetric(value=stored_docs_count, available=True),
        )

        return DashboardOverviewResponse(
            success=True,
            data=DashboardOverviewData(
                workspace_id=workspace_id,
                statistics=statistics,
            ),
        )

    def get_connected_accounts(
        self,
        workspace_id: str,
    ) -> ConnectedAccountsResponse:
        records = self.repository.list_connected_accounts(workspace_id)
        items = [
            ConnectedAccountItem(
                id=str(record["_id"]),
                provider=str(record.get("provider", "unknown")),
                email_address=str(record.get("email_address", "")),
                display_name=str(record.get("display_name", "")),
                connection_status=str(
                    record.get("account_status")
                    or record.get("connection_status")
                    or "unknown"
                ),
            )
            for record in records
        ]
        return ConnectedAccountsResponse(success=True, data=items)

    def get_recent_activity(
        self,
        workspace_id: str,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> RecentActivityResponse:
        records, total = self.repository.list_recent_activity(
            workspace_id,
            limit=limit,
            offset=offset,
        )
        items = [
            ActivityItem(
                id=str(record["_id"]),
                activity_type=str(record.get("activity_type", "event")),
                description=str(record.get("description", "")),
                created_at=ensure_utc(record["created_at"]),
            )
            for record in records
        ]
        return RecentActivityResponse(
            success=True,
            data=RecentActivityData(
                items=items,
                total=total,
                limit=limit,
                offset=offset,
            ),
        )
