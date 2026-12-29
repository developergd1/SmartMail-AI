"""Authentication, user registration, refresh-session, and password-recovery endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse

from app.api.dependencies.auth import AuthContext, get_current_auth_context
from app.core.config import get_settings
from app.middleware.rate_limiter import enforce_rate_limit, get_client_ip
from app.schemas.auth import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
)
from app.services.auth_service import (
    AuthService,
    serialize_user_public,
    serialize_workspace_public,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_refresh_cookie(response: Response, token: str, max_age_seconds: int) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=max_age_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=f"{settings.api_v1_prefix}/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.cookie_name,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=f"{settings.api_v1_prefix}/auth",
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account and isolated independent workspace",
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
) -> AuthResponse:
    enforce_rate_limit(request, scope="auth_register", max_attempts=10)
    service = AuthService()
    result = service.register(payload, client_ip=get_client_ip(request))
    _set_refresh_cookie(response, result.refresh_token, result.refresh_max_age_seconds)
    return result.payload


@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user or Super Admin and issue JWT + HttpOnly refresh cookie",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
) -> AuthResponse:
    enforce_rate_limit(request, scope="auth_login_ip", max_attempts=20)
    service = AuthService()
    result = service.login(payload, client_ip=get_client_ip(request))
    _set_refresh_cookie(response, result.refresh_token, result.refresh_max_age_seconds)
    return result.payload


@router.post(
    "/refresh",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate HttpOnly refresh session and issue a fresh access token",
)
def refresh_token(request: Request, response: Response):
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.cookie_name)
    service = AuthService()
    try:
        result = service.refresh_session(raw_refresh, client_ip=get_client_ip(request))
    except HTTPException as exc:
        err_response = JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )
        _clear_refresh_cookie(err_response)
        return err_response
    _set_refresh_cookie(response, result.refresh_token, result.refresh_max_age_seconds)
    return result.payload


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke refresh session and clear cookie",
)
def logout(request: Request, response: Response) -> MessageResponse:
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.cookie_name)
    service = AuthService()
    service.logout(raw_refresh, client_ip=get_client_ip(request))
    _clear_refresh_cookie(response)
    return MessageResponse(message="Logged out successfully.")


@router.get(
    "/me",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Return verified current user and workspace context",
)
def get_current_me(
    auth: AuthContext = Depends(get_current_auth_context),
) -> AuthResponse:
    return AuthResponse(
        access_token=None,
        expires_in=None,
        user=serialize_user_public(auth.user),
        workspace=serialize_workspace_public(auth.workspace),
    )


@router.post(
    "/request-approval",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit or refresh an admin approval request for the authenticated user",
)
def request_admin_approval(
    request: Request,
    auth: AuthContext = Depends(get_current_auth_context),
) -> AuthResponse:
    enforce_rate_limit(
        request,
        scope="auth_request_approval",
        max_attempts=10,
        subject_key=auth.user_id,
    )
    service = AuthService()
    return service.request_approval(
        user_id=auth.user_id,
        workspace_id=auth.workspace_id,
        client_ip=get_client_ip(request),
    )


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Request a password reset email (always returns generic response)",
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
) -> MessageResponse:
    enforce_rate_limit(request, scope="auth_forgot_password", max_attempts=5)
    service = AuthService()
    return service.request_password_reset(
        payload.email,
        client_ip=get_client_ip(request),
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Reset password with single-use token and revoke active sessions",
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
) -> MessageResponse:
    enforce_rate_limit(request, scope="auth_reset_password", max_attempts=10)
    service = AuthService()
    return service.reset_password(payload, client_ip=get_client_ip(request))
