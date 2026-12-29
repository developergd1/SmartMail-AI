"""Reusable on-demand OAuth token management and concurrent-refresh locking."""

from datetime import timedelta
from threading import Lock

from fastapi import HTTPException, status
from pymongo.database import Database

from app.core.audit import log_security_event
from app.core.encryption import (
    CredentialEncryptionError,
    decrypt_credential,
    encrypt_credential,
)
from app.models.enums import EmailAccountStatus, EmailProvider
from app.repositories.email_account_repository import EmailAccountRepository
from app.services.oauth_providers import (
    GmailOAuthClient,
    OAuthProviderError,
    OutlookOAuthClient,
)
from app.utils.datetime import ensure_utc, utc_now

_NEAR_EXPIRY_BUFFER = timedelta(seconds=120)


class TokenManagerService:
    """Handles expiry checks, on-demand OAuth token refresh, and per-account refresh locks."""

    _locks_guard = Lock()
    _account_locks: dict[str, Lock] = {}

    def __init__(self, database: Database | None = None) -> None:
        self.repo = EmailAccountRepository(database)
        self.gmail_client = GmailOAuthClient()
        self.outlook_client = OutlookOAuthClient()

    @classmethod
    def _get_lock(cls, account_id: str) -> Lock:
        with cls._locks_guard:
            if account_id not in cls._account_locks:
                cls._account_locks[account_id] = Lock()
            return cls._account_locks[account_id]

    def _provider_client(self, provider: EmailProvider):
        if provider == EmailProvider.GMAIL:
            return self.gmail_client
        if provider == EmailProvider.OUTLOOK:
            return self.outlook_client
        raise ValueError(f"Provider {provider} does not use OAuth tokens.")

    def get_valid_access_token(
        self,
        *,
        workspace_id: str,
        account_id: str,
    ) -> str:
        """Return a decrypted, non-expired OAuth access token, refreshing on demand if needed."""
        account = self.repo.find_account_with_credentials(workspace_id, account_id)
        if account is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Email account not found.",
            )

        if account["account_status"] == EmailAccountStatus.DISCONNECTED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This email account is disconnected.",
            )

        provider = EmailProvider(account["provider"])
        expires_at = account.get("token_expires_at")
        encrypted_access = account.get("encrypted_access_token")

        if (
            encrypted_access
            and expires_at is not None
            and ensure_utc(expires_at) > utc_now() + _NEAR_EXPIRY_BUFFER
        ):
            try:
                return decrypt_credential(
                    encrypted_access,
                    workspace_id=workspace_id,
                    provider=str(provider),
                )
            except CredentialEncryptionError as exc:
                self.repo.update_status(
                    workspace_id=workspace_id,
                    account_id=account_id,
                    status=EmailAccountStatus.RECONNECT_REQUIRED,
                    error_code="decryption_failed",
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Stored credentials cannot be unlocked. Please reconnect this account.",
                ) from exc

        # Acquire per-account lock to prevent concurrent refresh races.
        lock = self._get_lock(account_id)
        with lock:
            account = self.repo.find_account_with_credentials(workspace_id, account_id)
            if account is None or account["account_status"] == EmailAccountStatus.DISCONNECTED:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This email account is no longer connected.",
                )

            expires_at = account.get("token_expires_at")
            encrypted_access = account.get("encrypted_access_token")
            if (
                encrypted_access
                and expires_at is not None
                and ensure_utc(expires_at) > utc_now() + _NEAR_EXPIRY_BUFFER
            ):
                return decrypt_credential(
                    encrypted_access,
                    workspace_id=workspace_id,
                    provider=str(provider),
                )

            encrypted_refresh = account.get("encrypted_refresh_token")
            if not encrypted_refresh:
                self.repo.update_status(
                    workspace_id=workspace_id,
                    account_id=account_id,
                    status=EmailAccountStatus.RECONNECT_REQUIRED,
                    error_code="missing_refresh_token",
                    clear_access_token=True,
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No refresh token is available. Please reconnect this account.",
                )

            try:
                raw_refresh = decrypt_credential(
                    encrypted_refresh,
                    workspace_id=workspace_id,
                    provider=str(provider),
                )
            except CredentialEncryptionError as exc:
                self.repo.update_status(
                    workspace_id=workspace_id,
                    account_id=account_id,
                    status=EmailAccountStatus.RECONNECT_REQUIRED,
                    error_code="decryption_failed",
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Stored refresh credentials are invalid. Please reconnect this account.",
                ) from exc

            client = self._provider_client(provider)
            try:
                bundle = client.refresh_access_token(raw_refresh)
            except OAuthProviderError as exc:
                next_status = (
                    EmailAccountStatus.RECONNECT_REQUIRED
                    if exc.is_revoked
                    else EmailAccountStatus.EXPIRED
                )
                self.repo.update_status(
                    workspace_id=workspace_id,
                    account_id=account_id,
                    status=next_status,
                    error_code=exc.error_code,
                    clear_access_token=exc.is_revoked,
                )
                log_security_event(
                    "email_account.token_refresh",
                    workspace_id=workspace_id,
                    target_id=account_id,
                    outcome="failure",
                    detail=exc.error_code,
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Authorization expired or revoked. Please reconnect this email account.",
                ) from exc

            new_enc_access = encrypt_credential(
                bundle.access_token,
                workspace_id=workspace_id,
                provider=str(provider),
            )
            new_enc_refresh = (
                encrypt_credential(
                    bundle.refresh_token,
                    workspace_id=workspace_id,
                    provider=str(provider),
                )
                if bundle.refresh_token
                else None
            )
            new_expires_at = (
                utc_now() + timedelta(seconds=bundle.expires_in)
                if bundle.expires_in
                else utc_now() + timedelta(minutes=55)
            )

            self.repo.update_oauth_tokens(
                workspace_id=workspace_id,
                account_id=account_id,
                encrypted_access_token=new_enc_access,
                encrypted_refresh_token=new_enc_refresh,
                token_expires_at=new_expires_at,
            )
            log_security_event(
                "email_account.token_refresh",
                workspace_id=workspace_id,
                target_id=account_id,
            )
            return bundle.access_token
