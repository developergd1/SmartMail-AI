"""Workspace-isolated API routes for SmartMail AI Bulk Email Campaign Manager."""

from datetime import datetime
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse

from app.api.dependencies.auth import AuthContext, require_approved_user
from app.middleware.rate_limiter import enforce_rate_limit, get_client_ip
from app.schemas.campaign import (
    BulkRecipientActionRequest,
    CampaignAIGenerateRequest,
    CampaignAIGenerateResponse,
    CampaignAnalyticsResponse,
    CampaignCreateRequest,
    CampaignImportApplyResponse,
    CampaignImportRecipientsRequest,
    CampaignListResponse,
    CampaignPreviewResponse,
    CampaignRecipientItem,
    CampaignRecipientsResponse,
    CampaignSendConfirmRequest,
    CampaignSheetSwitchRequest,
    CampaignSingleResponse,
    CampaignUpdateRequest,
    CampaignValidationResponse,
    ManualRecipientRequest,
    SpreadsheetImportResponse,
    SuppressionCreateRequest,
    SuppressionEntryItem,
    SuppressionListResponse,
)
from app.services.campaign_ai_service import CampaignAIService
from app.services.campaign_service import CampaignService

router = APIRouter(prefix="/campaigns", tags=["Bulk Email Campaigns"])


@router.get(
    "/unsubscribe",
    response_class=HTMLResponse,
    summary="Handle recipient unsubscribe link securely via signed HMAC token",
)
def unsubscribe_recipient(token: str = Query(..., min_length=10)) -> HTMLResponse:
    service = CampaignService()
    email = service.handle_public_unsubscribe(token)
    html_body = f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Unsubscribed – SmartMail AI</title></head>
<body style="background:#0A0A0A;color:#FFFFFF;font-family:sans-serif;padding:48px;text-align:center;">
  <div style="max-width:480px;margin:0 auto;border:1px solid rgba(255,255,255,0.1);background:#0F0F11;padding:32px;">
    <h1 style="font-size:20px;font-weight:400;margin:0 0 12px;">You have been unsubscribed</h1>
    <p style="font-size:14px;color:#A1A1AA;line-height:1.6;">
      <strong>{email}</strong> has been added to this workspace suppression list and will no longer receive future campaign emails.
    </p>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html_body, status_code=status.HTTP_200_OK)


@router.get(
    "/suppressions",
    response_model=SuppressionListResponse,
    summary="List workspace-level suppressed / unsubscribed email addresses",
)
def list_suppressions(
    auth: AuthContext = Depends(require_approved_user),
) -> SuppressionListResponse:
    service = CampaignService()
    items = service.list_suppressions(workspace_id=auth.workspace_id)
    return SuppressionListResponse(success=True, data=items)


@router.post(
    "/suppressions",
    response_model=SuppressionEntryItem,
    status_code=status.HTTP_201_CREATED,
    summary="Add an email address to the workspace suppression list",
)
def add_suppression(
    payload: SuppressionCreateRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> SuppressionEntryItem:
    service = CampaignService()
    return service.add_suppression(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        payload=payload,
    )


@router.delete(
    "/suppressions/{suppression_id}",
    summary="Remove an address from the workspace suppression list",
)
def remove_suppression(
    suppression_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, object]:
    service = CampaignService()
    service.delete_suppression(workspace_id=auth.workspace_id, suppression_id=suppression_id)
    return {"success": True, "message": "Suppression entry removed."}


@router.post(
    "/import",
    response_model=SpreadsheetImportResponse,
    summary="Upload and parse an .xlsx, .xls, or .csv recipient spreadsheet",
)
async def upload_spreadsheet_import(
    request: Request,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_approved_user),
) -> SpreadsheetImportResponse:
    enforce_rate_limit(request, scope="campaign_import", max_attempts=20, window_seconds=300, subject_key=auth.user_id)
    content = await file.read()
    service = CampaignService()
    data = service.parse_spreadsheet_import(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        filename=file.filename or "",
        content_type=file.content_type,
        content=content,
    )
    return SpreadsheetImportResponse(
        success=True,
        message="Spreadsheet parsed successfully.",
        data=data,
    )


@router.post(
    "/import/sheets",
    response_model=SpreadsheetImportResponse,
    summary="Switch active worksheet(s) on a parsed multi-sheet spreadsheet import",
)
def switch_import_sheets(
    payload: CampaignSheetSwitchRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> SpreadsheetImportResponse:
    service = CampaignService()
    data = service.switch_import_sheets(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        import_id=payload.import_id,
        selected_sheets=payload.selected_sheets,
    )
    return SpreadsheetImportResponse(
        success=True,
        message="Worksheet selection updated.",
        data=data,
    )


@router.post(
    "/ai/generate-template",
    response_model=CampaignAIGenerateResponse,
    summary="Generate one reusable personalized campaign email template using Gemini + LangChain",
)
def generate_ai_campaign_template(
    payload: CampaignAIGenerateRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignAIGenerateResponse:
    enforce_rate_limit(request, scope="campaign_ai", max_attempts=15, window_seconds=300, subject_key=auth.user_id)
    ai_service = CampaignAIService()
    data = ai_service.generate_campaign_template(payload)
    return CampaignAIGenerateResponse(success=True, data=data)


@router.post(
    "",
    response_model=CampaignSingleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new workspace-isolated bulk email campaign draft",
)
def create_campaign(
    payload: CampaignCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.create_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )
    return CampaignSingleResponse(success=True, message="Campaign draft created.", data=camp)


@router.get(
    "",
    response_model=CampaignListResponse,
    summary="List paginated workspace campaigns and dashboard metrics",
)
def list_campaigns(
    page: int = Query(default=1, ge=1, le=500),
    limit: int = Query(default=10, ge=1, le=50),
    search: str | None = Query(default=None, max_length=120),
    status_filter: str = Query(default="all", alias="status"),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort_by: Literal["created_at", "updated_at", "campaign_name", "status", "total_recipients"] = Query(
        default="created_at"
    ),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignListResponse:
    service = CampaignService()
    data = service.list_campaigns(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        page=page,
        limit=limit,
        search=search,
        status_filter=status_filter,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return CampaignListResponse(success=True, data=data)


@router.get(
    "/{campaign_id}",
    response_model=CampaignSingleResponse,
    summary="Get a single workspace-owned campaign",
)
def get_campaign(
    campaign_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    return CampaignSingleResponse(
        success=True,
        data=service.get_campaign(
            workspace_id=auth.workspace_id,
            owner_user_id=auth.user_id,
            campaign_id=campaign_id,
        ),
    )


@router.put(
    "/{campaign_id}",
    response_model=CampaignSingleResponse,
    summary="Update a draft, validated, or paused campaign",
)
def update_campaign(
    campaign_id: str,
    payload: CampaignUpdateRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.update_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        payload=payload,
    )
    return CampaignSingleResponse(success=True, message="Campaign updated.", data=camp)


@router.delete(
    "/{campaign_id}",
    summary="Delete an unstarted campaign draft",
)
def delete_campaign(
    campaign_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, object]:
    service = CampaignService()
    service.delete_draft(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        client_ip=get_client_ip(request),
    )
    return {"success": True, "message": "Campaign draft deleted."}


@router.post(
    "/{campaign_id}/duplicate",
    response_model=CampaignSingleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Duplicate an existing campaign template and valid recipient list as a new draft",
)
def duplicate_campaign(
    campaign_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.duplicate_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
    )
    return CampaignSingleResponse(success=True, message="Campaign duplicated as draft.", data=camp)


@router.post(
    "/{campaign_id}/import-recipients",
    response_model=CampaignImportApplyResponse,
    summary="Map spreadsheet columns and extract/validate campaign recipients",
)
def import_recipients_into_campaign(
    campaign_id: str,
    payload: CampaignImportRecipientsRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignImportApplyResponse:
    service = CampaignService()
    data = service.apply_import_to_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        payload=payload,
    )
    return CampaignImportApplyResponse(
        success=True,
        message="Recipients imported and validated.",
        data=data,
    )


@router.get(
    "/{campaign_id}/recipients",
    response_model=CampaignRecipientsResponse,
    summary="List paginated recipients for a workspace campaign",
)
def list_campaign_recipients(
    campaign_id: str,
    page: int = Query(default=1, ge=1, le=2000),
    limit: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=120),
    validation_status: str = Query(default="all"),
    status_filter: str = Query(default="all", alias="status"),
    sort_by: Literal[
        "row_number",
        "normalized_email",
        "name",
        "company",
        "validation_status",
        "status",
    ] = Query(default="row_number"),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignRecipientsResponse:
    service = CampaignService()
    data = service.list_recipients(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        page=page,
        limit=limit,
        search=search,
        validation_status=validation_status,
        status_filter=status_filter,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return CampaignRecipientsResponse(success=True, data=data)


@router.post(
    "/{campaign_id}/recipients",
    response_model=CampaignRecipientItem,
    status_code=status.HTTP_201_CREATED,
    summary="Manually add one recipient into a draft campaign",
)
def add_manual_recipient(
    campaign_id: str,
    payload: ManualRecipientRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignRecipientItem:
    service = CampaignService()
    return service.add_manual_recipient(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        payload=payload,
    )


@router.post(
    "/{campaign_id}/recipients/bulk-action",
    response_model=CampaignSingleResponse,
    summary="Select, deselect, or remove specific campaign recipients",
)
def bulk_recipient_action(
    campaign_id: str,
    payload: BulkRecipientActionRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.apply_recipient_action(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        payload=payload,
    )
    return CampaignSingleResponse(success=True, message="Recipients updated.", data=camp)


@router.delete(
    "/{campaign_id}/recipients/{recipient_id}",
    response_model=CampaignSingleResponse,
    summary="Remove a single recipient from a draft campaign",
)
def delete_single_recipient(
    campaign_id: str,
    recipient_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.apply_recipient_action(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        payload=BulkRecipientActionRequest(recipient_ids=[recipient_id], action="remove"),
    )
    return CampaignSingleResponse(success=True, message="Recipient removed.", data=camp)


@router.post(
    "/{campaign_id}/validate",
    response_model=CampaignValidationResponse,
    summary="Validate campaign configuration, recipients, sender account, and placeholders",
)
def validate_campaign(
    campaign_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignValidationResponse:
    service = CampaignService()
    data = service.validate_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
    )
    return CampaignValidationResponse(success=True, data=data)


@router.get(
    "/{campaign_id}/preview",
    response_model=CampaignPreviewResponse,
    summary="Preview personalized email subject and body for recipient N",
)
def preview_campaign(
    campaign_id: str,
    index: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignPreviewResponse:
    service = CampaignService()
    data = service.preview_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        index=index,
    )
    return CampaignPreviewResponse(success=True, data=data)


@router.post(
    "/{campaign_id}/send",
    response_model=CampaignSingleResponse,
    summary="Confirm and queue a bulk email campaign for durable background delivery",
)
def send_campaign(
    campaign_id: str,
    payload: CampaignSendConfirmRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    enforce_rate_limit(request, scope="campaign_send", max_attempts=10, window_seconds=300, subject_key=auth.user_id)
    service = CampaignService()
    camp = service.confirm_and_start_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )
    return CampaignSingleResponse(
        success=True,
        message="Campaign queued for background delivery.",
        data=camp,
    )


@router.post(
    "/{campaign_id}/pause",
    response_model=CampaignSingleResponse,
    summary="Pause an active or queued campaign",
)
def pause_campaign(
    campaign_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.pause_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        client_ip=get_client_ip(request),
    )
    return CampaignSingleResponse(success=True, message="Campaign paused.", data=camp)


@router.post(
    "/{campaign_id}/resume",
    response_model=CampaignSingleResponse,
    summary="Resume a paused campaign",
)
def resume_campaign(
    campaign_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.resume_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        client_ip=get_client_ip(request),
    )
    return CampaignSingleResponse(success=True, message="Campaign resumed.", data=camp)


@router.post(
    "/{campaign_id}/cancel",
    response_model=CampaignSingleResponse,
    summary="Cancel an active or queued campaign safely",
)
def cancel_campaign(
    campaign_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.cancel_campaign(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        client_ip=get_client_ip(request),
    )
    return CampaignSingleResponse(success=True, message="Campaign cancelled.", data=camp)


@router.post(
    "/{campaign_id}/retry-failed",
    response_model=CampaignSingleResponse,
    summary="Retry eligible failed recipients cleanly without duplicating sends",
)
def retry_failed_recipients(
    campaign_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.retry_failed_recipients(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        client_ip=get_client_ip(request),
    )
    return CampaignSingleResponse(
        success=True,
        message="Eligible failed recipients queued for retry.",
        data=camp,
    )


@router.post(
    "/{campaign_id}/recipients/{recipient_id}/retry",
    response_model=CampaignSingleResponse,
    summary="Retry a single eligible failed recipient cleanly without duplicating sends",
)
def retry_single_recipient(
    campaign_id: str,
    recipient_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignSingleResponse:
    service = CampaignService()
    camp = service.retry_failed_recipients(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        recipient_ids=[recipient_id],
        client_ip=get_client_ip(request),
    )
    return CampaignSingleResponse(
        success=True,
        message="Recipient queued for retry.",
        data=camp,
    )


@router.get(
    "/{campaign_id}/analytics",
    response_model=CampaignAnalyticsResponse,
    summary="Get detailed campaign analytics and job progress",
)
def get_campaign_analytics(
    campaign_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> CampaignAnalyticsResponse:
    service = CampaignService()
    data = service.get_analytics(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
    )
    return CampaignAnalyticsResponse(success=True, data=data)


@router.get(
    "/{campaign_id}/export",
    summary="Download formula-safe CSV of recipients (all, clean, or invalid)",
)
def export_campaign_csv(
    campaign_id: str,
    mode: Literal["all", "clean", "invalid"] = Query(default="all"),
    auth: AuthContext = Depends(require_approved_user),
) -> Response:
    service = CampaignService()
    csv_text, filename = service.export_recipients_csv(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        campaign_id=campaign_id,
        mode=mode,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
