"""Workspace-scoped repository for dashboard overview, connected accounts, and activity."""

from typing import Any
from pymongo import DESCENDING
from pymongo.database import Database

from app.core.database import require_database
from app.models.collections import (
    ACTIVITY_LOGS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
)
from app.models.enums import EmailAccountStatus
from app.repositories.base import WorkspaceScopedRepository
from app.repositories.document_repository import DocumentRepository


class ConnectedAccountsRepository(WorkspaceScopedRepository):
    """Queries connected email accounts strictly scoped to `workspace_id`."""

    collection_name = EMAIL_ACCOUNTS_COLLECTION

    def count_accounts(self, workspace_id: str) -> int:
        # Count active/non-disconnected accounts in the workspace.
        return self.count_in_workspace(
            workspace_id,
            {
                "account_status": {"$ne": str(EmailAccountStatus.DISCONNECTED)},
                "connection_status": {"$ne": str(EmailAccountStatus.DISCONNECTED)},
            },
        )

    def list_accounts(self, workspace_id: str) -> list[dict[str, Any]]:
        # Explicitly project only safe fields; never retrieve encrypted tokens or passwords.
        cursor = self.collection.find(
            self._scope_filter(
                workspace_id,
                {
                    "account_status": {"$ne": str(EmailAccountStatus.DISCONNECTED)},
                    "connection_status": {"$ne": str(EmailAccountStatus.DISCONNECTED)},
                },
            ),
            {
                "_id": 1,
                "workspace_id": 1,
                "provider": 1,
                "email_address": 1,
                "display_name": 1,
                "account_status": 1,
                "connection_status": 1,
                "created_at": 1,
            },
        ).sort("created_at", DESCENDING)
        return list(cursor)


class ActivityRepository(WorkspaceScopedRepository):
    """Queries workspace activity records strictly scoped to `workspace_id`."""

    collection_name = ACTIVITY_LOGS_COLLECTION

    def list_recent_activity(
        self,
        workspace_id: str,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        scoped = self._scope_filter(workspace_id)
        total = self.collection.count_documents(scoped)
        cursor = (
            self.collection.find(scoped)
            .sort("created_at", DESCENDING)
            .skip(offset)
            .limit(limit)
        )
        return list(cursor), total


class DashboardRepository:
    """Facade coordinating workspace-scoped dashboard data queries."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database
        self.accounts = ConnectedAccountsRepository(database)
        self.activity = ActivityRepository(database)
        self.documents = DocumentRepository(database)

    @property
    def db(self) -> Database:
        return self._override_db if self._override_db is not None else require_database()

    def count_connected_accounts(self, workspace_id: str) -> int:
        return self.accounts.count_accounts(workspace_id)

    def count_stored_documents(self, workspace_id: str) -> int:
        return self.documents.count_available_documents(workspace_id)

    def list_connected_accounts(self, workspace_id: str) -> list[dict[str, Any]]:
        return self.accounts.list_accounts(workspace_id)

    def list_recent_activity(
        self,
        workspace_id: str,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        return self.activity.list_recent_activity(
            workspace_id,
            limit=limit,
            offset=offset,
        )
