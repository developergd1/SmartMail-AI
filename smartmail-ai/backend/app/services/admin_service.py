"""Service layer for minimal Platform Super Admin user management."""

from fastapi import HTTPException, status
from pymongo import DESCENDING
from pymongo.database import Database

from app.core.audit import log_security_event
from app.core.database import require_database
from app.core.security import resolve_user_approval_status
from app.models.collections import (
    ACTIVITY_LOGS_COLLECTION,
    AI_CONVERSATIONS_COLLECTION,
    DOCUMENTS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
    EMAIL_HISTORY_COLLECTION,
    USER_ACTIVITY_EVENTS_COLLECTION,
)
from app.models.enums import (
    AccountStatus,
    AccountType,
    ApprovalStatus,
    DocumentStatus,
    EmailAccountStatus,
    EmailSendStatus,
)
from app.repositories.refresh_session_repository import RefreshSessionRepository
from app.repositories.user_repository import UserRepository
from app.repositories.workspace_repository import WorkspaceRepository
from app.schemas.admin import (
    AdminActivityFeedResponse,
    AdminActivityItem,
    AdminUserActivitySummaryResponse,
    AdminUserResponse,
    AdminUserWorkspaceStats,
)
from app.utils.datetime import ensure_utc


def serialize_admin_user(user: dict) -> AdminUserResponse:
    return AdminUserResponse(
        id=user["_id"],
        full_name=user["full_name"],
        email=user["email"],
        account_type=AccountType(user["account_type"]),
        workspace_id=user["workspace_id"],
        company_name=user.get("company_name"),
        status=AccountStatus(user["status"]),
        approval_status=resolve_user_approval_status(user),
        approval_requested_at=ensure_utc(user["approval_requested_at"])
        if user.get("approval_requested_at")
        else None,
        approved_at=ensure_utc(user["approved_at"])
        if user.get("approved_at")
        else None,
        approved_by=user.get("approved_by"),
        approval_note=user.get("approval_note"),
        created_at=ensure_utc(user["created_at"]),
        updated_at=ensure_utc(user["updated_at"]),
        last_login_at=ensure_utc(user["last_login_at"])
        if user.get("last_login_at")
        else None,
    )


class AdminService:
    """Platform-level Super Admin operations over registered accounts."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database
        self.user_repo = UserRepository(database)
        self.workspace_repo = WorkspaceRepository(database)
        self.session_repo = RefreshSessionRepository(database)

    @property
    def db(self) -> Database:
        return self._override_db if self._override_db is not None else require_database()

    def list_users(
        self,
        *,
        approval_status: ApprovalStatus | None = None,
    ) -> list[AdminUserResponse]:
        users = self.user_repo.list_all_users(approval_status=approval_status)
        return [serialize_admin_user(item) for item in users]

    def list_pending_approvals(self) -> list[AdminUserResponse]:
        users = self.user_repo.list_pending_approvals()
        return [serialize_admin_user(item) for item in users]

    def get_user(self, user_id: str) -> AdminUserResponse:
        user = self.user_repo.find_by_id_global(user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found.",
            )
        return serialize_admin_user(user)

    def update_user_status(
        self,
        *,
        actor_super_admin_id: str,
        target_user_id: str,
        new_status: AccountStatus,
        client_ip: str | None = None,
    ) -> AdminUserResponse:
        target = self.user_repo.find_by_id_global(target_user_id)
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found.",
            )

        if target["account_type"] == AccountType.SUPER_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The Platform Super Admin account cannot be deactivated.",
            )

        updated = self.user_repo.update_status_by_id(target_user_id, new_status)
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found.",
            )

        self.workspace_repo.update_status_by_owner(target_user_id, new_status)

        if new_status == AccountStatus.SUSPENDED:
            self.session_repo.revoke_all_for_user(target_user_id)

        log_security_event(
            "admin.user.status_changed",
            workspace_id=updated["workspace_id"],
            actor_user_id=actor_super_admin_id,
            target_id=target_user_id,
            ip=client_ip,
            detail=str(new_status),
        )
        return serialize_admin_user(updated)

    def update_user_approval(
        self,
        *,
        actor_super_admin_id: str,
        target_user_id: str,
        approval_status: ApprovalStatus,
        note: str | None = None,
        client_ip: str | None = None,
    ) -> AdminUserResponse:
        target = self.user_repo.find_by_id_global(target_user_id)
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found.",
            )

        if target["account_type"] == AccountType.SUPER_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The Platform Super Admin account approval status cannot be modified.",
            )

        updated = self.user_repo.update_approval_status_by_id(
            target_user_id,
            approval_status=approval_status,
            admin_user_id=actor_super_admin_id,
            note=note,
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found.",
            )

        log_security_event(
            "admin.user.approval_changed",
            workspace_id=updated["workspace_id"],
            actor_user_id=actor_super_admin_id,
            target_id=target_user_id,
            ip=client_ip,
            detail=str(approval_status),
        )
        return serialize_admin_user(updated)

    def _collect_activity_items(
        self,
        *,
        user_id: str | None = None,
        activity_type: str | None = None,
    ) -> list[AdminActivityItem]:
        all_users = self.user_repo.list_all_users()
        users_by_id: dict[str, dict] = {}
        users_by_workspace: dict[str, dict] = {}
        for u in all_users:
            if u.get("account_type") == AccountType.SUPER_ADMIN:
                continue
            users_by_id[str(u["_id"])] = u
            if u.get("workspace_id"):
                users_by_workspace[str(u["workspace_id"])] = u

        query: dict = {}
        if user_id:
            target = users_by_id.get(user_id)
            if target is None:
                return []
            query["workspace_id"] = target["workspace_id"]
        if activity_type:
            query["activity_type"] = activity_type.strip()

        raw_records: list[dict] = []
        for col_name in (ACTIVITY_LOGS_COLLECTION, USER_ACTIVITY_EVENTS_COLLECTION):
            cursor = (
                self.db[col_name]
                .find(query)
                .sort("created_at", DESCENDING)
                .limit(500)
            )
            raw_records.extend(list(cursor))

        items: list[AdminActivityItem] = []
        for rec in raw_records:
            ws_id = str(rec.get("workspace_id") or "")
            rec_uid = str(rec.get("user_id")) if rec.get("user_id") else None
            if user_id and rec_uid and rec_uid != user_id:
                continue
            owner = (
                users_by_id.get(rec_uid)
                if rec_uid
                else users_by_workspace.get(ws_id)
            )
            if owner is None:
                owner = users_by_workspace.get(ws_id)
            if owner is None:
                continue
            if user_id and str(owner["_id"]) != user_id:
                continue

            items.append(
                AdminActivityItem(
                    id=str(rec["_id"]),
                    user_id=str(owner["_id"]),
                    user_full_name=str(owner.get("full_name") or "User"),
                    user_email=str(owner.get("email") or ""),
                    workspace_id=ws_id,
                    activity_type=str(rec.get("activity_type") or "event"),
                    description=str(rec.get("description") or ""),
                    created_at=ensure_utc(rec["created_at"]),
                )
            )

        items.sort(key=lambda item: item.created_at, reverse=True)
        return items

    def list_platform_activity(
        self,
        *,
        user_id: str | None = None,
        activity_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> AdminActivityFeedResponse:
        items = self._collect_activity_items(
            user_id=user_id,
            activity_type=activity_type,
        )
        total = len(items)
        sliced = items[offset : offset + limit]
        return AdminActivityFeedResponse(
            items=sliced,
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_user_activity_summary(
        self,
        target_user_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> AdminUserActivitySummaryResponse:
        target = self.user_repo.find_by_id_global(target_user_id)
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found.",
            )
        if target.get("account_type") == AccountType.SUPER_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Super Admin accounts do not have workspace user activity.",
            )

        ws_id = str(target["workspace_id"])
        items = self._collect_activity_items(user_id=target_user_id)
        total = len(items)

        stats = AdminUserWorkspaceStats(
            emails_sent_count=self.db[EMAIL_HISTORY_COLLECTION].count_documents(
                {"workspace_id": ws_id, "send_status": str(EmailSendStatus.SENT)}
            ),
            drafts_count=self.db[EMAIL_HISTORY_COLLECTION].count_documents(
                {"workspace_id": ws_id, "send_status": str(EmailSendStatus.DRAFT)}
            ),
            documents_count=self.db[DOCUMENTS_COLLECTION].count_documents(
                {
                    "workspace_id": ws_id,
                    "is_deleted": {"$ne": True},
                    "document_status": str(DocumentStatus.AVAILABLE),
                }
            ),
            connected_accounts_count=self.db[EMAIL_ACCOUNTS_COLLECTION].count_documents(
                {
                    "workspace_id": ws_id,
                    "account_status": {"$ne": str(EmailAccountStatus.DISCONNECTED)},
                }
            ),
            ai_conversations_count=self.db[AI_CONVERSATIONS_COLLECTION].count_documents(
                {"workspace_id": ws_id}
            ),
            total_activities=total,
        )

        return AdminUserActivitySummaryResponse(
            user=serialize_admin_user(target),
            stats=stats,
            items=items[offset : offset + limit],
            total=total,
            limit=limit,
            offset=offset,
        )
