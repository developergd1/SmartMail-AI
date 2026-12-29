"""Service layer for authenticated user's profile, password security, sessions, and deletion."""

from fastapi import HTTPException, status
from pymongo.database import Database

from app.core.activity import record_user_activity_event
from app.core.audit import log_security_event
from app.core.database import require_database
from app.core.security import hash_password, resolve_user_approval_status, verify_password
from app.models.collections import DOCUMENTS_COLLECTION, EMAIL_HISTORY_COLLECTION
from app.models.enums import AccountStatus, AccountType, DocumentStatus
from app.repositories.email_account_repository import EmailAccountRepository
from app.repositories.refresh_session_repository import RefreshSessionRepository
from app.repositories.user_repository import UserRepository
from app.repositories.workspace_repository import WorkspaceRepository
from app.schemas.auth import MessageResponse
from app.schemas.user import (
    AccountDeleteRequest,
    ChangePasswordRequest,
    UserPreferences,
    UserProfileResponse,
    UserProfileUpdateRequest,
    WorkspaceProfileResponse,
    WorkspaceProfileUpdateRequest,
)
from app.utils.datetime import ensure_utc, utc_now


def serialize_user_profile(user: dict) -> UserProfileResponse:
    raw_prefs = user.get("preferences")
    prefs = UserPreferences(**raw_prefs) if isinstance(raw_prefs, dict) else UserPreferences()
    return UserProfileResponse(
        id=user["_id"],
        full_name=user["full_name"],
        email=user["email"],
        account_type=AccountType(user["account_type"]),
        workspace_id=user["workspace_id"],
        company_name=user.get("company_name"),
        phone_number=user.get("phone_number"),
        timezone=str(user.get("timezone") or "UTC"),
        preferences=prefs,
        status=AccountStatus(user["status"]),
        approval_status=resolve_user_approval_status(user),
        created_at=ensure_utc(user["created_at"]),
        updated_at=ensure_utc(user["updated_at"]),
        last_login_at=ensure_utc(user["last_login_at"])
        if user.get("last_login_at")
        else None,
    )


def serialize_workspace_profile(workspace: dict) -> WorkspaceProfileResponse:
    return WorkspaceProfileResponse(
        id=workspace["_id"],
        owner_user_id=workspace["owner_user_id"],
        workspace_name=workspace["workspace_name"],
        company_name=workspace.get("company_name"),
        industry=workspace.get("industry"),
        website=workspace.get("website"),
        business_phone=workspace.get("business_phone"),
        business_address=workspace.get("business_address"),
        country=workspace.get("country"),
        timezone=str(workspace.get("timezone") or "UTC"),
        status=AccountStatus(workspace["status"]),
        created_at=ensure_utc(workspace["created_at"]),
        updated_at=ensure_utc(workspace["updated_at"]),
    )


class UserService:
    """Manages personal profile, workspace metadata, password security, sessions, and deletion."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database
        self.user_repo = UserRepository(database)
        self.workspace_repo = WorkspaceRepository(database)
        self.session_repo = RefreshSessionRepository(database)
        self.account_repo = EmailAccountRepository(database)

    @property
    def db(self) -> Database:
        return self._override_db if self._override_db is not None else require_database()

    def get_my_profile(
        self,
        *,
        user_id: str,
        workspace_id: str,
    ) -> UserProfileResponse:
        user = self.user_repo.find_self(user_id, workspace_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User profile not found.",
            )
        return serialize_user_profile(user)

    def update_my_profile(
        self,
        *,
        user_id: str,
        workspace_id: str,
        payload: UserProfileUpdateRequest,
        client_ip: str | None = None,
    ) -> UserProfileResponse:
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return self.get_my_profile(user_id=user_id, workspace_id=workspace_id)

        updated = self.user_repo.update_self_profile(
            user_id=user_id,
            workspace_id=workspace_id,
            updates=updates,
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User profile not found.",
            )
        log_security_event(
            "user.profile_updated",
            workspace_id=workspace_id,
            actor_user_id=user_id,
            target_id=user_id,
            ip=client_ip,
        )
        record_user_activity_event(
            user_id=user_id,
            workspace_id=workspace_id,
            activity_type="profile_updated",
            description="Updated personal profile or preferences.",
        )
        return serialize_user_profile(updated)

    def get_my_workspace(
        self,
        *,
        user_id: str,
        workspace_id: str,
    ) -> WorkspaceProfileResponse:
        workspace = self.workspace_repo.find_by_id_owned(workspace_id, user_id)
        if workspace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found.",
            )
        return serialize_workspace_profile(workspace)

    def update_my_workspace(
        self,
        *,
        user_id: str,
        workspace_id: str,
        payload: WorkspaceProfileUpdateRequest,
        client_ip: str | None = None,
    ) -> WorkspaceProfileResponse:
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return self.get_my_workspace(user_id=user_id, workspace_id=workspace_id)

        updated = self.workspace_repo.update_profile_owned(
            workspace_id=workspace_id,
            owner_user_id=user_id,
            updates=updates,
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found.",
            )
        log_security_event(
            "workspace.profile_updated",
            workspace_id=workspace_id,
            actor_user_id=user_id,
            target_id=workspace_id,
            ip=client_ip,
        )
        record_user_activity_event(
            user_id=user_id,
            workspace_id=workspace_id,
            activity_type="workspace_updated",
            description="Updated workspace profile settings.",
        )
        return serialize_workspace_profile(updated)

    def change_my_password(
        self,
        *,
        user_id: str,
        workspace_id: str,
        current_session_id: str,
        payload: ChangePasswordRequest,
        client_ip: str | None = None,
    ) -> MessageResponse:
        user = self.user_repo.find_self(user_id, workspace_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found.",
            )

        if not verify_password(payload.current_password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )

        if verify_password(payload.new_password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password must be different from your current password.",
            )

        self.user_repo.update_password(
            user_id,
            hash_password(payload.new_password),
        )
        # Revoke all refresh sessions on password change for security.
        self.session_repo.revoke_all_for_user(user_id)

        log_security_event(
            "user.password_changed",
            workspace_id=workspace_id,
            actor_user_id=user_id,
            target_id=current_session_id,
            ip=client_ip,
        )
        record_user_activity_event(
            user_id=user_id,
            workspace_id=workspace_id,
            activity_type="password_changed",
            description="Changed account password.",
        )
        return MessageResponse(
            message="Password updated successfully. Please sign in again."
        )

    def revoke_all_sessions(
        self,
        *,
        user_id: str,
        workspace_id: str,
        client_ip: str | None = None,
    ) -> MessageResponse:
        self.session_repo.revoke_all_for_user(user_id)
        log_security_event(
            "user.sessions_revoked_all",
            workspace_id=workspace_id,
            actor_user_id=user_id,
            target_id=user_id,
            ip=client_ip,
        )
        return MessageResponse(
            message="All active refresh sessions have been revoked."
        )

    def delete_my_account(
        self,
        *,
        user_id: str,
        workspace_id: str,
        payload: AccountDeleteRequest,
        client_ip: str | None = None,
    ) -> MessageResponse:
        """Delete/anonymize user account & wipe credentials after password + explicit confirmation."""
        user = self.user_repo.find_self(user_id, workspace_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found.",
            )

        if AccountType(user["account_type"]) == AccountType.SUPER_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Platform Super Admin account cannot be deleted.",
            )

        if not verify_password(payload.current_password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )

        now = utc_now()
        # 1. Revoke all active sessions.
        self.session_repo.revoke_all_for_user(user_id)
        # 2. Wipe all connected email account credentials in this workspace.
        for acc in self.account_repo.list_accounts(workspace_id):
            self.account_repo.disconnect_account(
                workspace_id=workspace_id,
                account_id=str(acc["_id"]),
            )
        # 3. Soft-delete workspace email history and document metadata per retention policy.
        self.db[EMAIL_HISTORY_COLLECTION].update_many(
            {"workspace_id": workspace_id},
            {"$set": {"is_deleted": True, "deleted_at": now, "updated_at": now}},
        )
        self.db[DOCUMENTS_COLLECTION].update_many(
            {"workspace_id": workspace_id},
            {
                "$set": {
                    "is_deleted": True,
                    "document_status": str(DocumentStatus.DELETED),
                    "deleted_at": now,
                    "updated_at": now,
                }
            },
        )
        # 4. Suspend workspace and anonymize personal account data.
        self.workspace_repo.update_status_by_owner(user_id, AccountStatus.SUSPENDED)
        self.user_repo.anonymize_and_suspend_self(
            user_id=user_id,
            workspace_id=workspace_id,
        )

        log_security_event(
            "user.account_deleted",
            workspace_id=workspace_id,
            actor_user_id=user_id,
            target_id=user_id,
            ip=client_ip,
        )
        return MessageResponse(
            message="Your account has been deleted, credentials wiped, and sessions revoked."
        )
