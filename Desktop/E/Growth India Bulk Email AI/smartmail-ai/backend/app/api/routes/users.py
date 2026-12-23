"""Authenticated user's personal profile and password change endpoints."""

from fastapi import APIRouter, Depends, Request

from app.api.dependencies.auth import AuthContext, get_current_auth_context
from app.middleware.rate_limiter import get_client_ip
from app.schemas.auth import MessageResponse
from app.schemas.user import (
    ChangePasswordRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["User Profile"])


@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="View the authenticated user's profile",
)
def get_my_profile(
    auth: AuthContext = Depends(get_current_auth_context),
) -> UserProfileResponse:
    service = UserService()
    return service.get_my_profile(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
    )


@router.patch(
    "/me",
    response_model=UserProfileResponse,
    summary="Update permitted personal profile details",
)
def update_my_profile(
    payload: UserProfileUpdateRequest,
    auth: AuthContext = Depends(get_current_auth_context),
) -> UserProfileResponse:
    service = UserService()
    return service.update_my_profile(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
        payload=payload,
    )


@router.post(
    "/me/change-password",
    response_model=MessageResponse,
    summary="Change password securely for the authenticated user",
)
def change_my_password(
    payload: ChangePasswordRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth_context),
) -> MessageResponse:
    service = UserService()
    return service.change_my_password(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
        current_session_id=auth.session_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )
