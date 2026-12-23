"""Platform Super Admin user administration endpoints."""

from fastapi import APIRouter, Depends, Request

from app.api.dependencies.auth import AuthContext, require_super_admin
from app.middleware.rate_limiter import get_client_ip
from app.schemas.admin import AdminUserResponse, AdminUserStatusUpdateRequest
from app.services.admin_service import AdminService

router = APIRouter(prefix="/admin", tags=["Platform Admin"])


@router.get(
    "/users",
    response_model=list[AdminUserResponse],
    summary="List registered platform accounts (Super Admin only)",
)
def list_platform_users(
    _: AuthContext = Depends(require_super_admin),
) -> list[AdminUserResponse]:
    service = AdminService()
    return service.list_users()


@router.get(
    "/users/{user_id}",
    response_model=AdminUserResponse,
    summary="View a registered user account's platform details (Super Admin only)",
)
def get_platform_user(
    user_id: str,
    _: AuthContext = Depends(require_super_admin),
) -> AdminUserResponse:
    service = AdminService()
    return service.get_user(user_id)


@router.patch(
    "/users/{user_id}/status",
    response_model=AdminUserResponse,
    summary="Activate or suspend a registered user account (Super Admin only)",
)
def update_platform_user_status(
    user_id: str,
    payload: AdminUserStatusUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_super_admin),
) -> AdminUserResponse:
    service = AdminService()
    return service.update_user_status(
        actor_super_admin_id=auth.user_id,
        target_user_id=user_id,
        new_status=payload.status,
        client_ip=get_client_ip(request),
    )
