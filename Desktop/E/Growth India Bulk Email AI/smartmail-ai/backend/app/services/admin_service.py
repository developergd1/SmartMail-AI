"""Service layer for minimal Platform Super Admin user management."""

from fastapi import HTTPException, status
from pymongo.database import Database

from app.core.audit import log_security_event
from app.models.enums import AccountStatus, AccountType
from app.repositories.refresh_session_repository import RefreshSessionRepository
from app.repositories.user_repository import UserRepository
from app.repositories.workspace_repository import WorkspaceRepository
from app.schemas.admin import AdminUserResponse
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
        created_at=ensure_utc(user["created_at"]),
        updated_at=ensure_utc(user["updated_at"]),
        last_login_at=ensure_utc(user["last_login_at"])
        if user.get("last_login_at")
        else None,
    )


class AdminService:
    """Platform-level Super Admin operations over registered accounts."""

    def __init__(self, database: Database | None = None) -> None:
        self.user_repo = UserRepository(database)
        self.workspace_repo = WorkspaceRepository(database)
        self.session_repo = RefreshSessionRepository(database)

    def list_users(self) -> list[AdminUserResponse]:
        users = self.user_repo.list_all_users()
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
