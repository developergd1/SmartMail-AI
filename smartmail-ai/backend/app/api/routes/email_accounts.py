"""Workspace-isolated email account integration routes (Gmail, Outlook, SMTP)."""

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import RedirectResponse

from app.api.dependencies.auth import AuthContext, require_approved_user
from app.core.config import get_settings
from app.middleware.rate_limiter import enforce_rate_limit, get_client_ip
from app.models.enums import EmailProvider
from app.schemas.email_account import (
    EmailAccountActionResponse,
    EmailAccountDetailResponse,
    EmailAccountListResponse,
    OAuthConnectResponse,
    SmtpConnectRequest,
    SmtpTestRequest,
    SmtpTestResponse,
)
from app.services.email_account_service import EmailAccountService

router = APIRouter(prefix="/email-accounts", tags=["Email Accounts"])


def _extract_allowed_frontend_origin(request: Request) -> str | None:
    """Return request Origin if it matches configured CORS/frontend origins."""
    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    if not origin:
        return None
    allowed = {o.rstrip("/") for o in get_settings().cors_origins}
    return origin if origin in allowed else None


@router.get(
    "/gmail/connect",
    response_model=OAuthConnectResponse,
    summary="Generate Google OAuth 2.0 + PKCE authorization URL for Gmail",
)
def connect_gmail(
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> OAuthConnectResponse:
    enforce_rate_limit(request, scope="oauth_connect", max_attempts=20)
    service = EmailAccountService()
    return service.start_gmail_connect(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        client_ip=get_client_ip(request),
        frontend_origin=_extract_allowed_frontend_origin(request),
    )


@router.get(
    "/gmail/callback",
    summary="Google OAuth 2.0 callback handler",
)
def gmail_callback(
    request: Request,
    state: str | None = Query(default=None),
    code: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
) -> RedirectResponse:
    service = EmailAccountService()
    redirect_url = service.handle_oauth_callback(
        provider=EmailProvider.GMAIL,
        state=state,
        code=code,
        error=error,
        error_description=error_description,
        client_ip=get_client_ip(request),
    )
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)


@router.get(
    "/outlook/connect",
    response_model=OAuthConnectResponse,
    summary="Generate Microsoft OAuth 2.0 + PKCE authorization URL for Outlook",
)
def connect_outlook(
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> OAuthConnectResponse:
    enforce_rate_limit(request, scope="oauth_connect", max_attempts=20)
    service = EmailAccountService()
    return service.start_outlook_connect(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        client_ip=get_client_ip(request),
        frontend_origin=_extract_allowed_frontend_origin(request),
    )


@router.get(
    "/outlook/callback",
    summary="Microsoft OAuth 2.0 callback handler",
)
def outlook_callback(
    request: Request,
    state: str | None = Query(default=None),
    code: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
) -> RedirectResponse:
    service = EmailAccountService()
    redirect_url = service.handle_oauth_callback(
        provider=EmailProvider.OUTLOOK,
        state=state,
        code=code,
        error=error,
        error_description=error_description,
        client_ip=get_client_ip(request),
    )
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)


@router.post(
    "/smtp/test",
    response_model=SmtpTestResponse,
    summary="Test SMTP server connection and authentication without sending an email",
)
def test_smtp(
    payload: SmtpTestRequest,
    request: Request,
    _: AuthContext = Depends(require_approved_user),
) -> SmtpTestResponse:
    enforce_rate_limit(request, scope="smtp_test", max_attempts=15)
    service = EmailAccountService()
    return service.test_smtp(payload)


@router.post(
    "/smtp/connect",
    response_model=EmailAccountActionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Verify, encrypt, and save a custom SMTP account",
)
def connect_smtp(
    payload: SmtpConnectRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailAccountActionResponse:
    enforce_rate_limit(request, scope="smtp_connect", max_attempts=15)
    service = EmailAccountService()
    account = service.connect_smtp(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )
    return EmailAccountActionResponse(
        success=True,
        message="SMTP email account connected successfully.",
        data=account,
    )


@router.get(
    "",
    response_model=EmailAccountListResponse,
    summary="List connected email accounts in the authenticated workspace",
)
def list_email_accounts(
    auth: AuthContext = Depends(require_approved_user),
) -> EmailAccountListResponse:
    service = EmailAccountService()
    accounts = service.list_accounts(auth.workspace_id)
    return EmailAccountListResponse(success=True, data=accounts)


@router.get(
    "/{account_id}",
    response_model=EmailAccountDetailResponse,
    summary="Get details for a workspace-owned email account",
)
def get_email_account(
    account_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailAccountDetailResponse:
    service = EmailAccountService()
    account = service.get_account(
        workspace_id=auth.workspace_id,
        account_id=account_id,
    )
    return EmailAccountDetailResponse(success=True, data=account)


@router.post(
    "/{account_id}/validate",
    response_model=EmailAccountActionResponse,
    summary="Validate and refresh an existing connected email account",
)
def validate_email_account(
    account_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailAccountActionResponse:
    enforce_rate_limit(request, scope="account_validate", max_attempts=20)
    service = EmailAccountService()
    account = service.validate_account(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        account_id=account_id,
        client_ip=get_client_ip(request),
    )
    return EmailAccountActionResponse(
        success=True,
        message="Email account connection verified.",
        data=account,
    )


@router.post(
    "/{account_id}/set-default",
    response_model=EmailAccountActionResponse,
    summary="Set a connected email account as the default workspace sending account",
)
def set_default_email_account(
    account_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailAccountActionResponse:
    service = EmailAccountService()
    account = service.set_default_account(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        account_id=account_id,
        client_ip=get_client_ip(request),
    )
    return EmailAccountActionResponse(
        success=True,
        message="Default sending account updated.",
        data=account,
    )


@router.delete(
    "/{account_id}",
    response_model=EmailAccountActionResponse,
    summary="Disconnect an email account and permanently wipe stored credentials",
)
def disconnect_email_account(
    account_id: str,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> EmailAccountActionResponse:
    service = EmailAccountService()
    account = service.disconnect_account(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        account_id=account_id,
        client_ip=get_client_ip(request),
    )
    return EmailAccountActionResponse(
        success=True,
        message="Email account disconnected.",
        data=account,
    )
