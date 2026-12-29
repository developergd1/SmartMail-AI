"""Authenticated user's personal profile, password security, sessions, and deletion endpoints."""

from fastapi import APIRouter, Depends, Request

from app.api.dependencies.auth import AuthContext, require_approved_user
from app.middleware.rate_limiter import enforce_rate_limit, get_client_ip
from app.schemas.auth import MessageResponse
from app.schemas.user import (
    AccountDeleteRequest,
    ChangePasswordRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["User Profile"])


@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="View the authenticated user's profile and preferences",
)
def get_my_profile(
    auth: AuthContext = Depends(require_approved_user),
) -> UserProfileResponse:
    service = UserService()
    return service.get_my_profile(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
    )


@router.patch(
    "/me",
    response_model=UserProfileResponse,
    summary="Update permitted personal profile details and preferences",
)
def update_my_profile(
    payload: UserProfileUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> UserProfileResponse:
    service = UserService()
    return service.update_my_profile(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )


@router.post(
    "/me/change-password",
    response_model=MessageResponse,
    summary="Change password securely for the authenticated user",
)
def change_my_password(
    payload: ChangePasswordRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> MessageResponse:
    enforce_rate_limit(
        request,
        scope="change_password",
        max_attempts=5,
        window_seconds=300,
        subject_key=auth.user_id,
    )
    service = UserService()
    return service.change_my_password(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
        current_session_id=auth.session_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )


@router.post(
    "/me/logout-all",
    response_model=MessageResponse,
    summary="Revoke all active refresh sessions for the authenticated user",
)
def revoke_all_my_sessions(
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> MessageResponse:
    service = UserService()
    return service.revoke_all_sessions(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
        client_ip=get_client_ip(request),
    )


@router.post(
    "/me/delete-account",
    response_model=MessageResponse,
    summary="Delete account, wipe provider credentials, and revoke sessions after confirmation",
)
def delete_my_account(
    payload: AccountDeleteRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> MessageResponse:
    enforce_rate_limit(
        request,
        scope="delete_account",
        max_attempts=3,
        window_seconds=300,
        subject_key=auth.user_id,
    )
    service = UserService()
    return service.delete_my_account(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )
