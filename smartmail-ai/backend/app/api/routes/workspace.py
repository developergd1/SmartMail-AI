"""Authenticated workspace profile management routes (single-owner workspace metadata)."""

from fastapi import APIRouter, Depends, Request

from app.api.dependencies.auth import AuthContext, require_approved_user
from app.middleware.rate_limiter import get_client_ip
from app.schemas.user import WorkspaceProfileResponse, WorkspaceProfileUpdateRequest
from app.services.user_service import UserService

router = APIRouter(prefix="/workspace", tags=["Workspace Profile"])


@router.get(
    "",
    response_model=WorkspaceProfileResponse,
    summary="View the authenticated user's isolated workspace profile",
)
def get_my_workspace(
    auth: AuthContext = Depends(require_approved_user),
) -> WorkspaceProfileResponse:
    service = UserService()
    return service.get_my_workspace(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
    )


@router.patch(
    "",
    response_model=WorkspaceProfileResponse,
    summary="Update optional company/workspace profile metadata",
)
def update_my_workspace(
    payload: WorkspaceProfileUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> WorkspaceProfileResponse:
    service = UserService()
    return service.update_my_workspace(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )
