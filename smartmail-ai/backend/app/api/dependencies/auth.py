"""Authentication and Super Admin authorization FastAPI dependencies."""

from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError

from app.core.security import decode_access_token, resolve_user_approval_status
from app.models.enums import AccountStatus, AccountType, ApprovalStatus
from app.repositories.refresh_session_repository import RefreshSessionRepository
from app.repositories.user_repository import UserRepository
from app.repositories.workspace_repository import WorkspaceRepository
from app.utils.datetime import ensure_utc, utc_now

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    """Verified server-side user and independent workspace context."""

    user_id: str
    workspace_id: str
    account_type: AccountType
    approval_status: ApprovalStatus
    session_id: str
    user: dict
    workspace: dict


def get_current_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthContext:
    """Validate Bearer JWT and independently verify user, owned workspace, and session status."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required.",
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    user_id = payload["sub"]
    token_workspace_id = payload["workspace_id"]
    session_id = payload["sid"]

    user_repo = UserRepository()
    workspace_repo = WorkspaceRepository()
    session_repo = RefreshSessionRepository()

    user = user_repo.find_by_id_global(user_id)
    if user is None or user["workspace_id"] != token_workspace_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication context is invalid.",
        )

    if user["status"] != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is suspended.",
        )

    workspace = workspace_repo.find_by_id_owned(user["workspace_id"], user["_id"])
    if workspace is None or workspace["status"] != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace is inactive or suspended.",
        )

    session = session_repo.find_by_id(session_id)
    if (
        session is None
        or session["user_id"] != user["_id"]
        or session.get("revoked_at") is not None
        or ensure_utc(session["expires_at"]) <= utc_now()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is no longer active.",
        )

    # Resolve account_type and approval_status strictly from DB, never from JWT claims or client headers.
    current_account_type = AccountType(user["account_type"])
    current_approval_status = resolve_user_approval_status(user)
    return AuthContext(
        user_id=user["_id"],
        workspace_id=workspace["_id"],
        account_type=current_account_type,
        approval_status=current_approval_status,
        session_id=session_id,
        user=user,
        workspace=workspace,
    )


def require_approved_user(
    auth: AuthContext = Depends(get_current_auth_context),
) -> AuthContext:
    """Restrict workspace feature endpoints to admin-approved normal user accounts."""
    if auth.account_type == AccountType.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Super Admin accounts are restricted to the Admin Console.",
        )
    if auth.approval_status == ApprovalStatus.REJECTED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account approval request was declined by the administrator.",
        )
    if auth.approval_status != ApprovalStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is pending admin approval.",
        )
    return auth


def require_super_admin(
    auth: AuthContext = Depends(get_current_auth_context),
) -> AuthContext:
    """Restrict access strictly to the single global Platform Super Admin."""
    if auth.account_type != AccountType.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Super Admin access required.",
        )
    return auth
