"""Workspace-isolated outbound email sending and status API routes."""

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request

from app.api.dependencies.auth import AuthContext, require_approved_user
from app.core.config import get_settings
from app.middleware.rate_limiter import enforce_rate_limit, get_client_ip
from app.schemas.email_sending import (
    BulkEmailSendResponse,
    EmailHistoryListResponse,
    EmailSendRequest,
    EmailSendResponse,
    EmailSendingStatusResponse,
)
from app.services.email_sending_service import EmailSendingService

router = APIRouter(prefix="/emails", tags=["Email Sending"])


@router.post(
    "/send",
    response_model=EmailSendResponse,
    summary="Validate, attach workspace documents, and send an email via connected provider",
)
def send_email(
    payload: EmailSendRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailSendResponse:
    settings = get_settings()
    enforce_rate_limit(
        request,
        scope="email_send",
        max_attempts=settings.email_send_rate_limit_per_minute,
        window_seconds=60,
        subject_key=auth.user_id,
    )
    service = EmailSendingService()
    return service.send_email(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        request_data=payload,
        client_ip=get_client_ip(request),
    )


@router.post(
    "/send-bulk",
    response_model=BulkEmailSendResponse,
    summary="Send or schedule an email to up to 25,000 recipients in provider-safe background batches",
)
def send_bulk_email(
    payload: EmailSendRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> BulkEmailSendResponse:
    enforce_rate_limit(
        request,
        scope="email_bulk_send",
        max_attempts=15,
        window_seconds=60,
        subject_key=auth.user_id,
    )
    service = EmailSendingService()
    return service.start_bulk_send(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        request_data=payload,
        background_tasks=background_tasks,
        client_ip=get_client_ip(request),
    )


@router.get(
    "/bulk-status/{job_id}",
    response_model=BulkEmailSendResponse,
    summary="Get live progress for a bulk email dispatch job",
)
def get_bulk_email_status(
    job_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> BulkEmailSendResponse:
    service = EmailSendingService()
    job = service.get_bulk_status(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        job_id=job_id,
    )
    return BulkEmailSendResponse(
        success=True,
        message=f"Bulk email status: {job.status}.",
        data=job,
    )


@router.get(
    "/sending-status/{email_id}",
    response_model=EmailSendingStatusResponse,
    summary="Get sending status for an authenticated user's outbound email record",
)
def get_sending_status(
    email_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailSendingStatusResponse:
    service = EmailSendingService()
    record = service.get_sending_status(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        email_id=email_id,
    )
    return EmailSendingStatusResponse(success=True, data=record)


@router.get(
    "/history",
    response_model=EmailHistoryListResponse,
    summary="List recent outbound email sending records for the authenticated workspace",
)
def list_email_history(
    limit: int = Query(default=20, ge=1, le=100),
    auth: AuthContext = Depends(require_approved_user),
) -> EmailHistoryListResponse:
    service = EmailSendingService()
    records = service.list_sending_history(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        limit=limit,
    )
    return EmailHistoryListResponse(success=True, data=records)


@router.post(
    "/cancel-scheduled/{email_id}",
    response_model=EmailSendingStatusResponse,
    summary="Cancel a scheduled 1-to-1 email before it is sent",
)
def cancel_scheduled_email(
    email_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailSendingStatusResponse:
    service = EmailSendingService()
    record = service.cancel_scheduled_email(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        email_id=email_id,
        client_ip=get_client_ip(request),
    )
    return EmailSendingStatusResponse(success=True, data=record)
