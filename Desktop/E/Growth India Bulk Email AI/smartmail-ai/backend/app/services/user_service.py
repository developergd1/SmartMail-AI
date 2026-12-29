"""Service layer for authenticated user's own profile and password updates."""

from fastapi import HTTPException, status
from pymongo.database import Database

from app.core.audit import log_security_event
from app.core.security import hash_password, verify_password
from app.models.enums import AccountStatus, AccountType
from app.repositories.refresh_session_repository import RefreshSessionRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import MessageResponse
from app.schemas.user import (
    ChangePasswordRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from app.utils.datetime import ensure_utc


def serialize_user_profile(user: dict) -> UserProfileResponse:
    return UserProfileResponse(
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


class UserService:
    """Manages the authenticated user's personal profile and password changes."""

    def __init__(self, database: Database | None = None) -> None:
        self.user_repo = UserRepository(database)
        self.session_repo = RefreshSessionRepository(database)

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
        return serialize_user_profile(updated)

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
        return MessageResponse(
            message="Password updated successfully. Please sign in again."
        )
