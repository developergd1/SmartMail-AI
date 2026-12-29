"""Workspace-isolated Phase 8 Email History & Drafts API routes."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.dependencies.auth import AuthContext, require_approved_user
from app.middleware.rate_limiter import get_client_ip
from app.schemas.email_history import (
    DraftSaveRequest,
    DraftSaveResponse,
    EmailHistoryDeleteResponse,
    EmailHistoryDetailResponse,
    EmailHistoryListResponse,
    EmailHistorySummaryResponse,
)
from app.services.email_history_service import EmailHistoryService

router = APIRouter(prefix="/email-history", tags=["Email History"])


@router.get(
    "",
    response_model=EmailHistoryListResponse,
    summary="List paginated, searchable, filterable email history for the authenticated workspace",
)
def list_email_history(
    page: int = Query(default=1, ge=1, le=1000),
    limit: int = Query(default=10, ge=1, le=50),
    search: str | None = Query(default=None, max_length=120),
    status_filter: Literal["all", "sent", "draft", "failed", "sending", "queued"] = Query(
        default="all", alias="status"
    ),
    provider: Literal["all", "gmail", "outlook", "smtp"] = Query(default="all"),
    source: Literal["all", "compose", "campaign"] = Query(default="all"),
    campaign_id: str | None = Query(default=None, max_length=120),
    email_account_id: str | None = Query(default=None, max_length=120),
    has_attachments: bool | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort_by: Literal["created_at", "sent_at", "updated_at", "subject", "status"] = Query(
        default="created_at"
    ),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    auth: AuthContext = Depends(require_approved_user),
) -> EmailHistoryListResponse:
    service = EmailHistoryService()
    data = service.list_history(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        page=page,
        limit=limit,
        search=search,
        status_filter=status_filter,
        provider_filter=provider,
        source_filter=source,
        campaign_id=campaign_id,
        email_account_id=email_account_id,
        has_attachments=has_attachments,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return EmailHistoryListResponse(success=True, data=data)


@router.get(
    "/summary",
    response_model=EmailHistorySummaryResponse,
    summary="Get workspace email history summary counts",
)
def get_email_history_summary(
    auth: AuthContext = Depends(require_approved_user),
) -> EmailHistorySummaryResponse:
    service = EmailHistoryService()
    counts = service.get_summary(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
    )
    return EmailHistorySummaryResponse(success=True, data=counts)


@router.post(
    "/drafts",
    response_model=DraftSaveResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save a new workspace-isolated email draft",
)
def create_email_draft(
    payload: DraftSaveRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> DraftSaveResponse:
    service = EmailHistoryService()
    draft = service.create_draft(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )
    return DraftSaveResponse(
        success=True,
        message="Email draft saved.",
        data=draft,
    )


@router.put(
    "/drafts/{email_id}",
    response_model=DraftSaveResponse,
    summary="Update an existing workspace-isolated email draft",
)
def update_email_draft(
    email_id: str,
    payload: DraftSaveRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> DraftSaveResponse:
    service = EmailHistoryService()
    draft = service.update_draft(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        email_id=email_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )
    return DraftSaveResponse(
        success=True,
        message="Email draft updated.",
        data=draft,
    )


@router.get(
    "/{email_id}",
    response_model=EmailHistoryDetailResponse,
    summary="Get full workspace-owned email detail view",
)
def get_email_history_detail(
    email_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailHistoryDetailResponse:
    service = EmailHistoryService()
    detail = service.get_detail(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        email_id=email_id,
    )
    return EmailHistoryDetailResponse(success=True, data=detail)


@router.post(
    "/{email_id}/check-delivery",
    response_model=EmailHistoryDetailResponse,
    summary="Check and refresh delivery tracking status for a workspace email record",
)
def check_email_delivery_status(
    email_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailHistoryDetailResponse:
    service = EmailHistoryService()
    detail = service.check_delivery_status(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        email_id=email_id,
    )
    return EmailHistoryDetailResponse(success=True, data=detail)


@router.delete(
    "/{email_id}",
    response_model=EmailHistoryDeleteResponse,
    summary="Delete a workspace-owned email history or draft record",
)
def delete_email_history_record(
    email_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailHistoryDeleteResponse:
    service = EmailHistoryService()
    service.delete_record(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        email_id=email_id,
        client_ip=get_client_ip(request),
    )
    return EmailHistoryDeleteResponse(
        success=True,
        message="Email record deleted.",
    )
