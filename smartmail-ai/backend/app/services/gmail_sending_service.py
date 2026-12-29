"""Gmail API email sending service reusing Phase 4 OAuth + TokenManagerService."""

import base64
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from fastapi import HTTPException, status
import httpx
from pymongo.database import Database

from app.core.logging import logger
from app.models.enums import EmailAccountStatus
from app.repositories.email_account_repository import EmailAccountRepository
from app.schemas.email_sending import EmailSendingError
from app.services.attachment_service import ResolvedAttachment
from app.services.email_validation_service import ValidatedEmailPayload, build_mime_message
from app.services.token_manager import TokenManagerService


class GmailSendingService:
    """Dispatches emails through the Gmail API using workspace-owned OAuth tokens."""

    SEND_ENDPOINT = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"

    def __init__(
        self,
        database: Database | None = None,
        *,
        token_manager: TokenManagerService | None = None,
    ) -> None:
        self.account_repo = EmailAccountRepository(database)
        self.token_manager = token_manager or TokenManagerService(database)

    def send_email(
        self,
        *,
        workspace_id: str,
        account: dict[str, Any],
        payload: ValidatedEmailPayload,
        attachments: list[ResolvedAttachment],
        email_id: str,
    ) -> str:
        """Send an email via Gmail API and return the Gmail message ID."""
        _ = email_id
        account_id = str(account["_id"])
        try:
            access_token = self.token_manager.get_valid_access_token(
                workspace_id=workspace_id,
                account_id=account_id,
            )
        except HTTPException as exc:
            raise EmailSendingError(
                str(exc.detail),
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            ) from exc

        mime_message = build_mime_message(
            sender_email=str(account["email_address"]),
            sender_name=account.get("display_name"),
            payload=payload,
            attachments=attachments,
            include_bcc_header=True,
        )
        raw_b64 = base64.urlsafe_b64encode(mime_message.as_bytes()).decode("ascii")

        try:
            with httpx.Client(timeout=20.0) as client:
                response = client.post(
                    self.SEND_ENDPOINT,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json",
                    },
                    json={"raw": raw_b64},
                )
        except httpx.TimeoutException as exc:
            raise EmailSendingError(
                "Timed out while sending email through Gmail.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                error_code="NETWORK_TIMEOUT",
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("Gmail API HTTP error (%s).", type(exc).__name__)
            raise EmailSendingError(
                "Unable to reach Gmail service. Please retry.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                error_code="PROVIDER_UNAVAILABLE",
            ) from exc

        if response.status_code in {200, 201, 202}:
            data = response.json()
            return str(data.get("id") or "")

        self._raise_provider_error(
            response=response,
            workspace_id=workspace_id,
            account_id=account_id,
        )
        return ""

    def _raise_provider_error(
        self,
        *,
        response: httpx.Response,
        workspace_id: str,
        account_id: str,
    ) -> None:
        reason = ""
        message = ""
        try:
            err_body = response.json().get("error") or {}
            message = str(err_body.get("message") or "")
            errors = err_body.get("errors") or []
            if errors and isinstance(errors[0], dict):
                reason = str(errors[0].get("reason") or "")
        except ValueError:
            pass

        if response.status_code == 401 or reason in {
            "authError",
            "insufficientPermissions",
        }:
            self.account_repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.RECONNECT_REQUIRED,
                error_code="gmail_auth_revoked",
                clear_access_token=True,
            )
            raise EmailSendingError(
                "The connected Gmail account requires reauthorization.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            )

        if reason == "dailyLimitExceeded":
            raise EmailSendingError(
                "Gmail daily sending limit reached (typically ~500 emails/24h for personal Gmail). Wait 24 hours or switch to another connected account.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                error_code="PROVIDER_DAILY_QUOTA",
            )

        if response.status_code == 429 or reason in {
            "rateLimitExceeded",
            "userRateLimitExceeded",
            "quotaExceeded",
        }:
            retry_after: int | None = None
            raw_retry = response.headers.get("Retry-After") if hasattr(response, "headers") else None
            if isinstance(raw_retry, str) and raw_retry.strip().isdigit():
                retry_after = max(1, min(3600, int(raw_retry.strip())))
            raise EmailSendingError(
                "Gmail sending rate limit reached. SmartMail AI pauses and retries automatically; if it persists, wait a minute before sending the remaining recipients.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                error_code="PROVIDER_RATE_LIMIT",
                retry_after_seconds=retry_after,
            )

        if response.status_code == 403:
            self.account_repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.RECONNECT_REQUIRED,
                error_code="gmail_permission_denied",
            )
            raise EmailSendingError(
                "Gmail rejected the send permission. Please reconnect your Gmail account.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            )

        if response.status_code == 400:
            raise EmailSendingError(
                message or "Gmail rejected the email message format or recipients.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="PROVIDER_REJECTED",
            )

        raise EmailSendingError(
            "Gmail service is temporarily unavailable.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            error_code="PROVIDER_UNAVAILABLE",
        )

    @contextmanager
    def bulk_session(
        self,
        *,
        workspace_id: str,
        account: dict[str, Any],
    ) -> Iterator[Callable[[ValidatedEmailPayload, list[ResolvedAttachment], str], str]]:
        """Reuse OAuth token and persistent HTTP keep-alive connection across sequential chunks."""
        account_id = str(account["_id"])
        sender_email = str(account["email_address"])
        sender_name = account.get("display_name")

        def _fetch_token() -> str:
            try:
                return self.token_manager.get_valid_access_token(
                    workspace_id=workspace_id,
                    account_id=account_id,
                )
            except HTTPException as exc:
                raise EmailSendingError(
                    str(exc.detail),
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
                ) from exc

        token_state = {"token": _fetch_token()}
        with httpx.Client(timeout=20.0) as client:
            def _send_chunk(
                payload: ValidatedEmailPayload,
                attachments: list[ResolvedAttachment],
                _email_id: str,
            ) -> str:
                mime_message = build_mime_message(
                    sender_email=sender_email,
                    sender_name=sender_name,
                    payload=payload,
                    attachments=attachments,
                    include_bcc_header=True,
                )
                raw_b64 = base64.urlsafe_b64encode(mime_message.as_bytes()).decode("ascii")

                for attempt in range(2):
                    try:
                        response = client.post(
                            self.SEND_ENDPOINT,
                            headers={
                                "Authorization": f"Bearer {token_state['token']}",
                                "Content-Type": "application/json",
                            },
                            json={"raw": raw_b64},
                        )
                    except httpx.TimeoutException as exc:
                        raise EmailSendingError(
                            "Timed out while sending email through Gmail.",
                            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                            error_code="NETWORK_TIMEOUT",
                        ) from exc
                    except httpx.HTTPError as exc:
                        logger.warning("Gmail API HTTP error (%s).", type(exc).__name__)
                        raise EmailSendingError(
                            "Unable to reach Gmail service. Please retry.",
                            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            error_code="PROVIDER_UNAVAILABLE",
                        ) from exc

                    if response.status_code in {200, 201, 202}:
                        return str(response.json().get("id") or "")
                    if response.status_code == 401 and attempt == 0:
                        token_state["token"] = _fetch_token()
                        continue
                    self._raise_provider_error(
                        response=response,
                        workspace_id=workspace_id,
                        account_id=account_id,
                    )
                return ""

            yield _send_chunk
