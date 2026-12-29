"""Platform Super Admin user administration and approval endpoints."""

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies.auth import AuthContext, require_super_admin
from app.middleware.rate_limiter import get_client_ip
from app.models.enums import ApprovalStatus
from app.schemas.admin import (
    AdminActivityFeedResponse,
    AdminUserActivitySummaryResponse,
    AdminUserApprovalUpdateRequest,
    AdminUserResponse,
    AdminUserStatusUpdateRequest,
)
from app.services.admin_service import AdminService

router = APIRouter(prefix="/admin", tags=["Platform Admin"])


@router.get(
    "/users",
    response_model=list[AdminUserResponse],
    summary="List registered platform accounts (Super Admin only)",
)
def list_platform_users(
    approval_status: ApprovalStatus | None = Query(default=None),
    _: AuthContext = Depends(require_super_admin),
) -> list[AdminUserResponse]:
    service = AdminService()
    return service.list_users(approval_status=approval_status)


@router.get(
    "/approvals",
    response_model=list[AdminUserResponse],
    summary="List user accounts awaiting admin approval (Super Admin only)",
)
def list_pending_approvals(
    _: AuthContext = Depends(require_super_admin),
) -> list[AdminUserResponse]:
    service = AdminService()
    return service.list_pending_approvals()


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


@router.patch(
    "/users/{user_id}/approval",
    response_model=AdminUserResponse,
    summary="Approve or reject a user account's feature access (Super Admin only)",
)
def update_platform_user_approval(
    user_id: str,
    payload: AdminUserApprovalUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_super_admin),
) -> AdminUserResponse:
    service = AdminService()
    return service.update_user_approval(
        actor_super_admin_id=auth.user_id,
        target_user_id=user_id,
        approval_status=payload.approval_status,
        note=payload.note,
        client_ip=get_client_ip(request),
    )


@router.get(
    "/activity",
    response_model=AdminActivityFeedResponse,
    summary="View platform-wide user activity feed (Super Admin only)",
)
def list_platform_activity(
    user_id: str | None = Query(default=None),
    activity_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthContext = Depends(require_super_admin),
) -> AdminActivityFeedResponse:
    service = AdminService()
    return service.list_platform_activity(
        user_id=user_id,
        activity_type=activity_type,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/users/{user_id}/activity",
    response_model=AdminUserActivitySummaryResponse,
    summary="View a specific user's activity timeline and workspace stats (Super Admin only)",
)
def get_platform_user_activity(
    user_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthContext = Depends(require_super_admin),
) -> AdminUserActivitySummaryResponse:
    service = AdminService()
    return service.get_user_activity_summary(
        user_id,
        limit=limit,
        offset=offset,
    )
