"""Workspace-isolated dashboard API routes."""

from fastapi import APIRouter, Depends, Query

from app.api.dependencies.auth import AuthContext, get_current_auth_context
from app.schemas.dashboard import (
    ConnectedAccountsResponse,
    DashboardOverviewResponse,
    RecentActivityResponse,
)
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "/overview",
    response_model=DashboardOverviewResponse,
    summary="Get workspace dashboard overview statistics",
)
def get_dashboard_overview(
    auth: AuthContext = Depends(get_current_auth_context),
) -> DashboardOverviewResponse:
    service = DashboardService()
    return service.get_overview(auth.workspace_id)


@router.get(
    "/connected-accounts",
    response_model=ConnectedAccountsResponse,
    summary="List connected email accounts for the authenticated workspace",
)
def get_connected_accounts(
    auth: AuthContext = Depends(get_current_auth_context),
) -> ConnectedAccountsResponse:
    service = DashboardService()
    return service.get_connected_accounts(auth.workspace_id)


@router.get(
    "/recent-activity",
    response_model=RecentActivityResponse,
    summary="List paginated recent activity for the authenticated workspace",
)
def get_recent_activity(
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_current_auth_context),
) -> RecentActivityResponse:
    service = DashboardService()
    return service.get_recent_activity(
        auth.workspace_id,
        limit=limit,
        offset=offset,
    )
