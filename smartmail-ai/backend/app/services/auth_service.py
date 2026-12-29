"""Authentication, user registration, refresh-session rotation, and password recovery service."""

from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.activity import record_user_activity_event
from app.core.audit import log_security_event
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    generate_secure_token,
    hash_password,
    hash_token,
    normalize_email,
    resolve_user_approval_status,
    verify_password,
)
from app.middleware.rate_limiter import rate_limiter
from app.models.enums import AccountStatus, AccountType, ApprovalStatus
from app.repositories.password_reset_repository import PasswordResetRepository
from app.repositories.refresh_session_repository import RefreshSessionRepository
from app.repositories.user_repository import UserRepository
from app.repositories.workspace_repository import WorkspaceRepository
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    UserPublic,
    WorkspacePublic,
)
from app.services.email_delivery import get_email_delivery_provider
from app.utils.datetime import ensure_utc, utc_now


@dataclass
class AuthResultWithCookie:
    """Internal result pairing API payload with refresh cookie material."""

    payload: AuthResponse
    refresh_token: str
    refresh_max_age_seconds: int


def serialize_user_public(user: dict) -> UserPublic:
    """Serialize a user document into safe public representation."""
    return UserPublic(
        id=user["_id"],
        full_name=user["full_name"],
        email=user["email"],
        account_type=AccountType(user["account_type"]),
        workspace_id=user["workspace_id"],
        company_name=user.get("company_name"),
        status=AccountStatus(user["status"]),
        approval_status=resolve_user_approval_status(user),
        approval_requested_at=ensure_utc(user["approval_requested_at"])
        if user.get("approval_requested_at")
        else None,
        approved_at=ensure_utc(user["approved_at"])
        if user.get("approved_at")
        else None,
        approval_note=user.get("approval_note"),
        created_at=ensure_utc(user["created_at"]),
        last_login_at=ensure_utc(user["last_login_at"])
        if user.get("last_login_at")
        else None,
    )


def serialize_workspace_public(workspace: dict) -> WorkspacePublic:
    """Serialize a workspace document into safe public representation."""
    return WorkspacePublic(
        id=workspace["_id"],
        owner_user_id=workspace["owner_user_id"],
        workspace_name=workspace["workspace_name"],
        status=AccountStatus(workspace["status"]),
        created_at=ensure_utc(workspace["created_at"]),
    )


class AuthService:
    """Coordinates user registration, login, JWT/refresh rotation, and password resets."""

    def __init__(self, database: Database | None = None) -> None:
        self.user_repo = UserRepository(database)
        self.workspace_repo = WorkspaceRepository(database)
        self.session_repo = RefreshSessionRepository(database)
        self.reset_repo = PasswordResetRepository(database)

    def _issue_tokens_and_session(
        self,
        *,
        user: dict,
        workspace: dict,
        remember_me: bool,
    ) -> AuthResultWithCookie:
        settings = get_settings()
        now = utc_now()
        session_id = str(uuid4())
        raw_refresh_token = generate_secure_token()
        ttl_days = (
            settings.refresh_token_remember_days
            if remember_me
            else settings.refresh_token_expire_days
        )
        expires_delta = timedelta(days=ttl_days)

        self.session_repo.create(
            {
                "_id": session_id,
                "user_id": user["_id"],
                "token_hash": hash_token(raw_refresh_token),
                "remember_me": remember_me,
                "expires_at": now + expires_delta,
                "revoked_at": None,
                "replaced_by_session_id": None,
                "created_at": now,
                "last_used_at": now,
            }
        )

        access_token, expires_in = create_access_token(
            user_id=user["_id"],
            workspace_id=workspace["_id"],
            account_type=user["account_type"],
            session_id=session_id,
        )

        payload = AuthResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=expires_in,
            user=serialize_user_public(user),
            workspace=serialize_workspace_public(workspace),
        )
        return AuthResultWithCookie(
            payload=payload,
            refresh_token=raw_refresh_token,
            refresh_max_age_seconds=int(expires_delta.total_seconds()),
        )

    def register(
        self,
        request_data: RegisterRequest,
        *,
        client_ip: str | None = None,
    ) -> AuthResultWithCookie:
        """Create a normal user and an isolated independent workspace atomically."""
        email = normalize_email(request_data.email)

        if self.user_repo.find_by_email(email) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email is already registered.",
            )

        now = utc_now()
        user_id = str(uuid4())
        workspace_id = str(uuid4())
        workspace_name = (
            request_data.company_name
            if request_data.company_name
            else f"{request_data.full_name}'s Workspace"
        )

        workspace_doc = {
            "_id": workspace_id,
            "owner_user_id": user_id,
            "workspace_name": workspace_name,
            "status": AccountStatus.ACTIVE,
            "created_at": now,
            "updated_at": now,
        }
        user_doc = {
            "_id": user_id,
            "full_name": request_data.full_name,
            "email": email,
            "password_hash": hash_password(request_data.password),
            "account_type": AccountType.USER,
            "workspace_id": workspace_id,
            "company_name": request_data.company_name,
            "status": AccountStatus.ACTIVE,
            "approval_status": ApprovalStatus.PENDING,
            "approval_requested_at": now,
            "approved_at": None,
            "approved_by": None,
            "approval_note": None,
            "created_at": now,
            "updated_at": now,
            "last_login_at": now,
        }

        try:
            self.workspace_repo.create(workspace_doc)
        except DuplicateKeyError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to provision workspace for this account.",
            ) from exc

        try:
            self.user_repo.create(user_doc)
        except DuplicateKeyError as exc:
            self.workspace_repo.delete_by_id(workspace_id)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email is already registered.",
            ) from exc
        except Exception as exc:
            self.workspace_repo.delete_by_id(workspace_id)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Registration failed cleanly. Please try again.",
            ) from exc

        log_security_event(
            "auth.register",
            workspace_id=workspace_id,
            actor_user_id=user_id,
            target_id=user_id,
            ip=client_ip,
        )
        log_security_event(
            "auth.approval.requested",
            workspace_id=workspace_id,
            actor_user_id=user_id,
            target_id=user_id,
            ip=client_ip,
            detail="registration",
        )
        record_user_activity_event(
            user_id=user_id,
            workspace_id=workspace_id,
            activity_type="user_registered",
            description="Registered new account and submitted admin approval request.",
        )

        return self._issue_tokens_and_session(
            user=user_doc,
            workspace=workspace_doc,
            remember_me=False,
        )

    def login(
        self,
        request_data: LoginRequest,
        *,
        client_ip: str | None = None,
    ) -> AuthResultWithCookie:
        """Authenticate a user or the global Super Admin and create a refresh session."""
        settings = get_settings()
        email = normalize_email(request_data.email)
        fail_key = f"login_fail:{client_ip or 'unknown'}:{email}"

        if settings.rate_limit_enabled:
            blocked, retry_after = rate_limiter.is_blocked(
                fail_key,
                max_attempts=settings.login_max_attempts,
                window_seconds=settings.auth_rate_limit_window_seconds,
            )
            if blocked:
                log_security_event(
                    "auth.login",
                    outcome="blocked",
                    ip=client_ip,
                    detail="brute_force_threshold",
                )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many failed login attempts. Please wait before trying again.",
                    headers={"Retry-After": str(retry_after)},
                )

        user = self.user_repo.find_by_email(email)
        if user is None or not verify_password(request_data.password, user["password_hash"]):
            if settings.rate_limit_enabled:
                rate_limiter.record_failure(
                    fail_key,
                    window_seconds=settings.auth_rate_limit_window_seconds,
                )
            log_security_event(
                "auth.login",
                actor_user_id=user["_id"] if user else None,
                workspace_id=user["workspace_id"] if user else None,
                outcome="failure",
                ip=client_ip,
                detail="invalid_credentials",
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if user["status"] != AccountStatus.ACTIVE:
            log_security_event(
                "auth.login",
                workspace_id=user["workspace_id"],
                actor_user_id=user["_id"],
                outcome="denied",
                ip=client_ip,
                detail="account_suspended",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is suspended. Contact platform support.",
            )

        workspace = self.workspace_repo.find_by_id_owned(
            user["workspace_id"],
            user["_id"],
        )
        if workspace is None or workspace["status"] != AccountStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your workspace is currently unavailable.",
            )

        rate_limiter.clear_key(fail_key)
        self.user_repo.touch_last_login(user["_id"])
        if user.get("account_type") != AccountType.SUPER_ADMIN:
            if not user.get("approval_status"):
                self.user_repo.ensure_approval_pending(user["_id"])
                log_security_event(
                    "auth.approval.requested",
                    workspace_id=workspace["_id"],
                    actor_user_id=user["_id"],
                    target_id=user["_id"],
                    ip=client_ip,
                    detail="login_pending",
                )
        user = self.user_repo.find_by_id_global(user["_id"]) or user

        log_security_event(
            "auth.login",
            workspace_id=workspace["_id"],
            actor_user_id=user["_id"],
            ip=client_ip,
        )
        if user.get("account_type") != AccountType.SUPER_ADMIN:
            record_user_activity_event(
                user_id=user["_id"],
                workspace_id=workspace["_id"],
                activity_type="user_logged_in",
                description="Signed in to account.",
            )

        return self._issue_tokens_and_session(
            user=user,
            workspace=workspace,
            remember_me=request_data.remember_me,
        )

    def refresh_session(
        self,
        raw_refresh_token: str | None,
        *,
        client_ip: str | None = None,
    ) -> AuthResultWithCookie:
        """Rotate a valid refresh session and issue a fresh JWT access token."""
        if not raw_refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh session missing.",
            )

        session = self.session_repo.find_by_token_hash(hash_token(raw_refresh_token))
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh session.",
            )

        if session.get("revoked_at") is not None:
            self.session_repo.revoke_all_for_user(session["user_id"])
            log_security_event(
                "auth.refresh.reuse_detected",
                actor_user_id=session["user_id"],
                target_id=session["_id"],
                outcome="revoked_all",
                ip=client_ip,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh session has been revoked.",
            )

        if ensure_utc(session["expires_at"]) <= utc_now():
            self.session_repo.revoke_session(session["_id"])
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh session expired.",
            )

        user = self.user_repo.find_by_id_global(session["user_id"])
        if user is None or user["status"] != AccountStatus.ACTIVE:
            self.session_repo.revoke_all_for_user(session["user_id"])
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is suspended or unavailable.",
            )

        workspace = self.workspace_repo.find_by_id_owned(
            user["workspace_id"],
            user["_id"],
        )
        if workspace is None or workspace["status"] != AccountStatus.ACTIVE:
            self.session_repo.revoke_all_for_user(session["user_id"])
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Workspace is inactive or suspended.",
            )

        settings = get_settings()
        now = utc_now()
        new_session_id = str(uuid4())
        new_raw_token = generate_secure_token()
        remember_me = bool(session.get("remember_me", False))
        ttl_days = (
            settings.refresh_token_remember_days
            if remember_me
            else settings.refresh_token_expire_days
        )
        expires_delta = timedelta(days=ttl_days)

        rotated = self.session_repo.mark_rotated_atomic(
            session["_id"],
            replaced_by_session_id=new_session_id,
        )
        if not rotated:
            self.session_repo.revoke_all_for_user(session["user_id"])
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh session could not be rotated.",
            )

        self.session_repo.create(
            {
                "_id": new_session_id,
                "user_id": user["_id"],
                "token_hash": hash_token(new_raw_token),
                "remember_me": remember_me,
                "expires_at": now + expires_delta,
                "revoked_at": None,
                "replaced_by_session_id": None,
                "created_at": now,
                "last_used_at": now,
            }
        )

        access_token, expires_in = create_access_token(
            user_id=user["_id"],
            workspace_id=workspace["_id"],
            account_type=user["account_type"],
            session_id=new_session_id,
        )

        payload = AuthResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=expires_in,
            user=serialize_user_public(user),
            workspace=serialize_workspace_public(workspace),
        )
        return AuthResultWithCookie(
            payload=payload,
            refresh_token=new_raw_token,
            refresh_max_age_seconds=int(expires_delta.total_seconds()),
        )

    def request_approval(
        self,
        *,
        user_id: str,
        workspace_id: str,
        client_ip: str | None = None,
    ) -> AuthResponse:
        """Allow a non-approved user to submit or refresh an admin approval request."""
        user = self.user_repo.find_by_id_global(user_id)
        if user is None or user["workspace_id"] != workspace_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Account not found.",
            )
        if user.get("account_type") == AccountType.SUPER_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Super Admin accounts do not require approval.",
            )
        if resolve_user_approval_status(user) != ApprovalStatus.APPROVED:
            user = self.user_repo.request_reapproval(user_id) or user
            log_security_event(
                "auth.approval.requested",
                workspace_id=workspace_id,
                actor_user_id=user_id,
                target_id=user_id,
                ip=client_ip,
                detail="user_requested",
            )
            record_user_activity_event(
                user_id=user_id,
                workspace_id=workspace_id,
                activity_type="approval_requested",
                description="Submitted a request for admin approval.",
            )
        workspace = self.workspace_repo.find_by_id_owned(workspace_id, user_id)
        if workspace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found.",
            )
        return AuthResponse(
            access_token=None,
            expires_in=None,
            user=serialize_user_public(user),
            workspace=serialize_workspace_public(workspace),
        )

    def logout(
        self,
        raw_refresh_token: str | None,
        *,
        client_ip: str | None = None,
    ) -> None:
        """Revoke the current refresh session if present."""
        if not raw_refresh_token:
            return
        session = self.session_repo.find_by_token_hash(hash_token(raw_refresh_token))
        if session is not None:
            self.session_repo.revoke_session(session["_id"])
            log_security_event(
                "auth.logout",
                actor_user_id=session["user_id"],
                target_id=session["_id"],
                ip=client_ip,
            )
            user = self.user_repo.find_by_id_global(session["user_id"])
            if user is not None and user.get("account_type") != AccountType.SUPER_ADMIN:
                record_user_activity_event(
                    user_id=user["_id"],
                    workspace_id=user["workspace_id"],
                    activity_type="user_logged_out",
                    description="Signed out of session.",
                )

    def request_password_reset(
        self,
        raw_email: str,
        *,
        client_ip: str | None = None,
    ) -> MessageResponse:
        """Generate a single-use reset token and always return a generic response."""
        settings = get_settings()
        email = normalize_email(raw_email)
        user = self.user_repo.find_by_email(email)

        if user is not None and user["status"] == AccountStatus.ACTIVE:
            self.reset_repo.invalidate_unused_for_user(user["_id"])

            now = utc_now()
            raw_token = generate_secure_token()
            expires_at = now + timedelta(
                minutes=settings.password_reset_expire_minutes
            )

            self.reset_repo.create(
                {
                    "_id": str(uuid4()),
                    "user_id": user["_id"],
                    "token_hash": hash_token(raw_token),
                    "expires_at": expires_at,
                    "used_at": None,
                    "created_at": now,
                }
            )

            reset_link = (
                f"{settings.frontend_url.rstrip('/')}/reset-password?token={raw_token}"
            )
            get_email_delivery_provider().send_password_reset(
                recipient_email=user["email"],
                full_name=user["full_name"],
                reset_link=reset_link,
            )
            log_security_event(
                "auth.password_reset.requested",
                workspace_id=user["workspace_id"],
                actor_user_id=user["_id"],
                ip=client_ip,
            )

        return MessageResponse(
            message="If an account with that email exists, password reset instructions have been sent."
        )

    def reset_password(
        self,
        request_data: ResetPasswordRequest,
        *,
        client_ip: str | None = None,
    ) -> MessageResponse:
        """Validate reset token, update password, invalidate token, and revoke sessions."""
        reset_record = self.reset_repo.find_by_token_hash(
            hash_token(request_data.token)
        )
        if reset_record is None or reset_record.get("used_at") is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or already used password reset token.",
            )

        if ensure_utc(reset_record["expires_at"]) <= utc_now():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password reset token has expired.",
            )

        user = self.user_repo.find_by_id_global(reset_record["user_id"])
        if user is None or user["status"] != AccountStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Account is unavailable for password reset.",
            )

        consumed = self.reset_repo.mark_used_atomic(reset_record["_id"])
        if not consumed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password reset token has already been used.",
            )

        self.user_repo.update_password(
            user["_id"],
            hash_password(request_data.new_password),
        )
        self.session_repo.revoke_all_for_user(user["_id"])

        log_security_event(
            "auth.password_reset.completed",
            workspace_id=user["workspace_id"],
            actor_user_id=user["_id"],
            ip=client_ip,
        )

        return MessageResponse(
            message="Password has been reset successfully. You can now sign in."
        )
