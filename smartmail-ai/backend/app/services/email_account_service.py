"""Service layer orchestrating Gmail OAuth, Outlook OAuth, SMTP, validation, and disconnect."""

from datetime import timedelta
from urllib.parse import urlencode

from fastapi import HTTPException, status
from pymongo.database import Database

from app.core.audit import log_security_event
from app.core.config import get_settings
from app.core.database import require_database
from app.core.encryption import (
    CredentialEncryptionError,
    decrypt_credential,
    encrypt_credential,
)
from app.core.logging import logger
from app.core.security import generate_secure_token, hash_token, normalize_email
from app.models.enums import (
    AccountStatus,
    EmailAccountStatus,
    EmailProvider,
    SmtpEncryptionType,
)
from app.repositories.email_account_repository import (
    EmailAccountRepository,
    OAuthStateRepository,
    record_workspace_activity,
)
from app.repositories.workspace_repository import WorkspaceRepository
from app.schemas.email_account import (
    EmailAccountResponse,
    OAuthConnectResponse,
    SmtpConnectRequest,
    SmtpTestRequest,
    SmtpTestResponse,
)
from app.services.oauth_providers import (
    GmailOAuthClient,
    OAuthProviderError,
    OutlookOAuthClient,
    generate_pkce_pair,
)
from app.services.smtp_service import SmtpConnectionError, test_smtp_connection
from app.services.token_manager import TokenManagerService
from app.utils.datetime import ensure_utc, utc_now


def serialize_email_account(doc: dict) -> EmailAccountResponse:
    """Serialize safe account metadata without ever exposing encrypted or raw secrets."""
    return EmailAccountResponse(
        id=str(doc["_id"]),
        workspace_id=str(doc["workspace_id"]),
        owner_user_id=str(doc["owner_user_id"]),
        provider=EmailProvider(doc["provider"]),
        email_address=str(doc["email_address"]),
        display_name=str(doc["display_name"]),
        account_status=EmailAccountStatus(doc["account_status"]),
        is_default=bool(doc.get("is_default", False)),
        scopes=list(doc.get("scopes") or []),
        smtp_host=doc.get("smtp_host"),
        smtp_port=doc.get("smtp_port"),
        smtp_encryption=SmtpEncryptionType(doc["smtp_encryption"])
        if doc.get("smtp_encryption")
        else None,
        smtp_username=doc.get("smtp_username"),
        connected_at=ensure_utc(doc["connected_at"]) if doc.get("connected_at") else None,
        last_validated_at=ensure_utc(doc["last_validated_at"])
        if doc.get("last_validated_at")
        else None,
        last_error_code=doc.get("last_error_code"),
        created_at=ensure_utc(doc["created_at"]),
        updated_at=ensure_utc(doc["updated_at"]),
    )


class EmailAccountService:
    """Coordinates provider OAuth, SMTP testing/saving, validation, and disconnect."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database
        self.repo = EmailAccountRepository(database)
        self.state_repo = OAuthStateRepository(database)
        self.workspace_repo = WorkspaceRepository(database)
        self.gmail_client = GmailOAuthClient()
        self.outlook_client = OutlookOAuthClient()
        self.token_manager = TokenManagerService(database)

    @property
    def db(self) -> Database:
        return self._override_db if self._override_db is not None else require_database()

    def _start_oauth(
        self,
        *,
        provider: EmailProvider,
        workspace_id: str,
        owner_user_id: str,
        client_ip: str | None,
        frontend_origin: str | None = None,
    ) -> OAuthConnectResponse:
        settings = get_settings()
        raw_state = generate_secure_token()
        code_verifier, code_challenge = generate_pkce_pair()

        client = (
            self.gmail_client
            if provider == EmailProvider.GMAIL
            else self.outlook_client
        )
        auth_url, redirect_uri = client.build_authorization_url(
            state=raw_state,
            code_challenge=code_challenge,
        )

        self.state_repo.create_state(
            state_hash=hash_token(raw_state),
            provider=provider,
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            code_verifier=code_verifier,
            redirect_uri=redirect_uri,
            expires_at=utc_now() + timedelta(minutes=settings.oauth_state_expire_minutes),
            frontend_origin=frontend_origin,
        )

        log_security_event(
            f"email_account.{provider}.oauth_started",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            ip=client_ip,
        )
        return OAuthConnectResponse(provider=provider, authorization_url=auth_url)

    def start_gmail_connect(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        client_ip: str | None = None,
        frontend_origin: str | None = None,
    ) -> OAuthConnectResponse:
        return self._start_oauth(
            provider=EmailProvider.GMAIL,
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            client_ip=client_ip,
            frontend_origin=frontend_origin,
        )

    def start_outlook_connect(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        client_ip: str | None = None,
        frontend_origin: str | None = None,
    ) -> OAuthConnectResponse:
        return self._start_oauth(
            provider=EmailProvider.OUTLOOK,
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            client_ip=client_ip,
            frontend_origin=frontend_origin,
        )

    def _frontend_callback_redirect(
        self,
        *,
        provider: EmailProvider,
        status_value: str,
        email: str | None = None,
        error: str | None = None,
        frontend_origin: str | None = None,
    ) -> str:
        settings = get_settings()
        base_url = settings.frontend_base_url
        if frontend_origin:
            allowed = {o.rstrip("/") for o in settings.cors_origins}
            normalized = frontend_origin.rstrip("/")
            if normalized in allowed:
                base_url = normalized

        params: dict[str, str] = {"provider": str(provider), "status": status_value}
        if email:
            params["email"] = email
        if error:
            params["error"] = error
        return f"{base_url}/settings?{urlencode(params)}"

    def handle_oauth_callback(
        self,
        *,
        provider: EmailProvider,
        state: str | None,
        code: str | None,
        error: str | None,
        error_description: str | None,
        client_ip: str | None = None,
    ) -> str:
        """Process OAuth provider redirect, verify state/PKCE, encrypt tokens, and return redirect URL."""
        if not state:
            return self._frontend_callback_redirect(
                provider=provider,
                status_value="error",
                error="Missing OAuth state parameter.",
            )

        state_record = self.state_repo.consume_state_atomic(
            state_hash=hash_token(state),
            provider=provider,
        )
        if state_record is None or ensure_utc(state_record["expires_at"]) <= utc_now():
            return self._frontend_callback_redirect(
                provider=provider,
                status_value="error",
                error="OAuth session expired or invalid. Please try connecting again.",
            )

        workspace_id = state_record["workspace_id"]
        owner_user_id = state_record["owner_user_id"]
        origin_override = state_record.get("frontend_origin")

        if error:
            safe_reason = (
                "Authorization was cancelled."
                if error == "access_denied"
                else (error_description or "Provider authorization failed.")
            )
            log_security_event(
                f"email_account.{provider}.oauth_denied",
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                outcome="denied",
                ip=client_ip,
                detail=error,
            )
            return self._frontend_callback_redirect(
                provider=provider,
                status_value="error",
                error=safe_reason,
                frontend_origin=origin_override,
            )

        if not code:
            return self._frontend_callback_redirect(
                provider=provider,
                status_value="error",
                error="Authorization code missing from provider callback.",
                frontend_origin=origin_override,
            )

        workspace = self.workspace_repo.find_by_id_owned(workspace_id, owner_user_id)
        if workspace is None or workspace["status"] != AccountStatus.ACTIVE:
            return self._frontend_callback_redirect(
                provider=provider,
                status_value="error",
                error="Workspace is inactive or unavailable.",
                frontend_origin=origin_override,
            )

        client = (
            self.gmail_client
            if provider == EmailProvider.GMAIL
            else self.outlook_client
        )

        try:
            bundle = client.exchange_code(
                code=code,
                code_verifier=state_record["code_verifier"],
                redirect_uri=state_record["redirect_uri"],
            )
            identity = client.fetch_identity(bundle.access_token)
        except OAuthProviderError as exc:
            log_security_event(
                f"email_account.{provider}.oauth_exchange_failed",
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                outcome="failure",
                ip=client_ip,
                detail=exc.error_code,
            )
            return self._frontend_callback_redirect(
                provider=provider,
                status_value="error",
                error=str(exc),
                frontend_origin=origin_override,
            )

        # Ensure a refresh token exists either from this exchange or a prior connection.
        existing = self.repo.find_by_provider_and_email(
            workspace_id,
            provider,
            identity.email_address,
        )
        if bundle.refresh_token is None and (
            existing is None or not existing.get("encrypted_refresh_token")
        ):
            return self._frontend_callback_redirect(
                provider=provider,
                status_value="error",
                error="Provider did not return an offline refresh token. Please grant offline access and try again.",
                frontend_origin=origin_override,
            )

        try:
            enc_access = encrypt_credential(
                bundle.access_token,
                workspace_id=workspace_id,
                provider=str(provider),
            )
            enc_refresh = (
                encrypt_credential(
                    bundle.refresh_token,
                    workspace_id=workspace_id,
                    provider=str(provider),
                )
                if bundle.refresh_token
                else None
            )
        except CredentialEncryptionError as exc:
            logger.error("Credential encryption failed during OAuth callback: %s", exc)
            return self._frontend_callback_redirect(
                provider=provider,
                status_value="error",
                error="Server encryption key is not configured.",
                frontend_origin=origin_override,
            )

        expires_at = (
            utc_now() + timedelta(seconds=bundle.expires_in)
            if bundle.expires_in
            else utc_now() + timedelta(minutes=55)
        )

        saved = self.repo.upsert_oauth_account(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            provider=provider,
            email_address=identity.email_address,
            display_name=identity.display_name,
            encrypted_access_token=enc_access,
            encrypted_refresh_token=enc_refresh,
            token_expires_at=expires_at,
            scopes=bundle.scopes,
        )

        record_workspace_activity(
            self.db,
            workspace_id=workspace_id,
            activity_type="email_account_connected",
            description=f"Connected {provider.value} account ({identity.email_address})",
        )
        log_security_event(
            f"email_account.{provider}.connected",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=str(saved["_id"]),
            ip=client_ip,
        )

        return self._frontend_callback_redirect(
            provider=provider,
            status_value="connected",
            email=identity.email_address,
            frontend_origin=origin_override,
        )

    def test_smtp(self, payload: SmtpTestRequest) -> SmtpTestResponse:
        """Test custom SMTP connectivity and authentication without sending an email."""
        try:
            test_smtp_connection(
                host=payload.smtp_host,
                port=payload.smtp_port,
                username=payload.smtp_username,
                password=payload.smtp_password,
                encryption=payload.smtp_encryption,
            )
        except SmtpConnectionError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        return SmtpTestResponse(
            success=True,
            message="SMTP connection and authentication verified successfully.",
            smtp_host=payload.smtp_host,
            smtp_port=payload.smtp_port,
            smtp_encryption=payload.smtp_encryption,
        )

    def connect_smtp(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        payload: SmtpConnectRequest,
        client_ip: str | None = None,
    ) -> EmailAccountResponse:
        """Verify SMTP credentials, encrypt password with AES-256-GCM, and save account."""
        normalized_email = normalize_email(payload.email_address)
        existing = self.repo.find_by_provider_and_email(
            workspace_id,
            EmailProvider.SMTP,
            normalized_email,
        )
        if existing is not None and existing["account_status"] == EmailAccountStatus.CONNECTED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This SMTP email address is already connected in your workspace.",
            )

        try:
            test_smtp_connection(
                host=payload.smtp_host,
                port=payload.smtp_port,
                username=payload.smtp_username,
                password=payload.smtp_password,
                encryption=payload.smtp_encryption,
            )
        except SmtpConnectionError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        try:
            encrypted_pw = encrypt_credential(
                payload.smtp_password,
                workspace_id=workspace_id,
                provider=str(EmailProvider.SMTP),
            )
        except CredentialEncryptionError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Credential encryption is not configured on the server.",
            ) from exc

        saved = self.repo.upsert_smtp_account(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            email_address=normalized_email,
            display_name=payload.display_name,
            smtp_host=payload.smtp_host,
            smtp_port=payload.smtp_port,
            smtp_encryption=payload.smtp_encryption,
            smtp_username=payload.smtp_username,
            encrypted_smtp_password=encrypted_pw,
            existing_id=str(existing["_id"]) if existing is not None else None,
        )

        record_workspace_activity(
            self.db,
            workspace_id=workspace_id,
            activity_type="email_account_connected",
            description=f"Connected SMTP account ({normalized_email})",
        )
        log_security_event(
            "email_account.smtp.connected",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=str(saved["_id"]),
            ip=client_ip,
        )
        return serialize_email_account(saved)

    def list_accounts(self, workspace_id: str) -> list[EmailAccountResponse]:
        records = self.repo.list_accounts(workspace_id)
        return [serialize_email_account(item) for item in records]

    def get_account(
        self,
        *,
        workspace_id: str,
        account_id: str,
    ) -> EmailAccountResponse:
        doc = self.repo.find_account_public(workspace_id, account_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Email account not found.",
            )
        return serialize_email_account(doc)

    def validate_account(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        account_id: str,
        client_ip: str | None = None,
    ) -> EmailAccountResponse:
        account = self.repo.find_account_with_credentials(workspace_id, account_id)
        if account is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Email account not found.",
            )

        if account["account_status"] == EmailAccountStatus.DISCONNECTED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Disconnected accounts must be reconnected.",
            )

        provider = EmailProvider(account["provider"])
        if provider in {EmailProvider.GMAIL, EmailProvider.OUTLOOK}:
            access_token = self.token_manager.get_valid_access_token(
                workspace_id=workspace_id,
                account_id=account_id,
            )
            client = (
                self.gmail_client
                if provider == EmailProvider.GMAIL
                else self.outlook_client
            )
            try:
                client.fetch_identity(access_token)
            except OAuthProviderError as exc:
                self.repo.update_status(
                    workspace_id=workspace_id,
                    account_id=account_id,
                    status=(
                        EmailAccountStatus.RECONNECT_REQUIRED
                        if exc.is_revoked
                        else EmailAccountStatus.CONNECTION_FAILED
                    ),
                    error_code=exc.error_code,
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                ) from exc

            updated = self.repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.CONNECTED,
                error_code=None,
                validated_at=utc_now(),
            )
            return serialize_email_account(updated)  # type: ignore[arg-type]

        # SMTP validation
        encrypted_pw = account.get("encrypted_smtp_password")
        if not encrypted_pw:
            self.repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.RECONNECT_REQUIRED,
                error_code="missing_credentials",
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="SMTP credentials missing. Please reconnect this account.",
            )

        try:
            raw_pw = decrypt_credential(
                encrypted_pw,
                workspace_id=workspace_id,
                provider=str(EmailProvider.SMTP),
            )
            test_smtp_connection(
                host=account["smtp_host"],
                port=int(account["smtp_port"]),
                username=account["smtp_username"],
                password=raw_pw,
                encryption=SmtpEncryptionType(account["smtp_encryption"]),
            )
        except (CredentialEncryptionError, SmtpConnectionError) as exc:
            err_code = (
                exc.error_code
                if isinstance(exc, SmtpConnectionError)
                else "decryption_failed"
            )
            self.repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.CONNECTION_FAILED,
                error_code=err_code,
            )
            log_security_event(
                "email_account.smtp.validate_failed",
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                target_id=account_id,
                outcome="failure",
                ip=client_ip,
                detail=err_code,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        updated = self.repo.update_status(
            workspace_id=workspace_id,
            account_id=account_id,
            status=EmailAccountStatus.CONNECTED,
            error_code=None,
            validated_at=utc_now(),
        )
        return serialize_email_account(updated)  # type: ignore[arg-type]

    def set_default_account(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        account_id: str,
        client_ip: str | None = None,
    ) -> EmailAccountResponse:
        account = self.repo.find_account_public(workspace_id, account_id)
        if account is None or str(account.get("owner_user_id")) != owner_user_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Email account not found.",
            )
        if account["account_status"] == EmailAccountStatus.DISCONNECTED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Disconnected accounts cannot be set as the default sending account.",
            )
        updated = self.repo.set_default_account(
            workspace_id=workspace_id,
            account_id=account_id,
        )
        log_security_event(
            "email_account.set_default",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=account_id,
            ip=client_ip,
        )
        return serialize_email_account(updated)  # type: ignore[arg-type]

    def disconnect_account(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        account_id: str,
        client_ip: str | None = None,
    ) -> EmailAccountResponse:
        account = self.repo.find_account_with_credentials(workspace_id, account_id)
        if account is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Email account not found.",
            )

        provider = EmailProvider(account["provider"])
        remote_revoked: str = "not_applicable"

        if provider == EmailProvider.GMAIL:
            token_to_revoke = account.get("encrypted_refresh_token") or account.get(
                "encrypted_access_token"
            )
            if token_to_revoke:
                try:
                    raw_token = decrypt_credential(
                        token_to_revoke,
                        workspace_id=workspace_id,
                        provider=str(provider),
                    )
                    ok = self.gmail_client.revoke_token(raw_token)
                    remote_revoked = "revoked" if ok else "remote_revoke_failed"
                except CredentialEncryptionError:
                    remote_revoked = "local_decrypt_skipped"

        # Immediately wipe encrypted credentials locally regardless of remote revocation outcome.
        disconnected = self.repo.disconnect_account(
            workspace_id=workspace_id,
            account_id=account_id,
        )

        record_workspace_activity(
            self.db,
            workspace_id=workspace_id,
            activity_type="email_account_disconnected",
            description=f"Disconnected {provider.value} account ({account['email_address']})",
        )
        log_security_event(
            "email_account.disconnected",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=account_id,
            ip=client_ip,
            detail=f"remote_revocation={remote_revoked}",
        )
        return serialize_email_account(disconnected)  # type: ignore[arg-type]
