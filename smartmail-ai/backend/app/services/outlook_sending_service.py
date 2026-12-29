"""Microsoft Graph API email sending service reusing Phase 4 Outlook OAuth."""

import base64
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from fastapi import HTTPException, status
import httpx
from pymongo.database import Database

from app.core.logging import logger
from app.models.enums import EmailAccountStatus, EmailBodyType
from app.repositories.email_account_repository import EmailAccountRepository
from app.schemas.email_sending import EmailSendingError
from app.services.attachment_service import ResolvedAttachment
from app.services.email_validation_service import ValidatedEmailPayload
from app.services.token_manager import TokenManagerService


class OutlookSendingService:
    """Dispatches emails through Microsoft Graph `/v1.0/me/sendMail`."""

    SEND_ENDPOINT = "https://graph.microsoft.com/v1.0/me/sendMail"

    def __init__(
        self,
        database: Database | None = None,
        *,
        token_manager: TokenManagerService | None = None,
    ) -> None:
        self.account_repo = EmailAccountRepository(database)
        self.token_manager = token_manager or TokenManagerService(database)

    @staticmethod
    def _recipient_entries(addresses: list[str]) -> list[dict[str, dict[str, str]]]:
        return [{"emailAddress": {"address": addr}} for addr in addresses]

    def send_email(
        self,
        *,
        workspace_id: str,
        account: dict[str, Any],
        payload: ValidatedEmailPayload,
        attachments: list[ResolvedAttachment],
        email_id: str,
    ) -> str:
        """Send an email via Microsoft Graph `sendMail` and return a provider reference ID."""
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

        is_html = payload.body_type == EmailBodyType.HTML and payload.html_body is not None
        message_payload: dict[str, Any] = {
            "subject": payload.subject,
            "body": {
                "contentType": "HTML" if is_html else "Text",
                "content": payload.html_body if is_html else payload.text_body,
            },
            "toRecipients": self._recipient_entries(payload.to),
            "ccRecipients": self._recipient_entries(payload.cc),
            "bccRecipients": self._recipient_entries(payload.bcc),
            "internetMessageHeaders": [
                {"name": "X-SmartMail-Email-Id", "value": email_id},
                *(
                    [{"name": "List-Unsubscribe", "value": f"<{payload.unsubscribe_url}>"}]
                    if payload.unsubscribe_url
                    else []
                ),
            ],
        }
        if attachments:
            message_payload["attachments"] = [
                {
                    "@odata.type": "#microsoft.graph.fileAttachment",
                    "name": item.filename,
                    "contentType": item.mime_type,
                    "contentBytes": base64.b64encode(item.content).decode("ascii"),
                }
                for item in attachments
            ]

        try:
            with httpx.Client(timeout=20.0) as client:
                response = client.post(
                    self.SEND_ENDPOINT,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json",
                    },
                    json={"message": message_payload, "saveToSentItems": True},
                )
        except httpx.TimeoutException as exc:
            raise EmailSendingError(
                "Timed out while sending email through Outlook.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                error_code="NETWORK_TIMEOUT",
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("Microsoft Graph HTTP error (%s).", type(exc).__name__)
            raise EmailSendingError(
                "Unable to reach Microsoft Graph email service.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                error_code="PROVIDER_UNAVAILABLE",
            ) from exc

        if response.status_code in {200, 202}:
            request_id = response.headers.get("request-id") or response.headers.get(
                "client-request-id"
            )
            return request_id or f"outlook:{email_id}"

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
        code = ""
        message = ""
        try:
            err_body = response.json().get("error") or {}
            code = str(err_body.get("code") or "")
            message = str(err_body.get("message") or "")
        except ValueError:
            pass

        if response.status_code == 401 or code in {
            "InvalidAuthenticationToken",
            "TokenExpired",
        }:
            self.account_repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.RECONNECT_REQUIRED,
                error_code="outlook_auth_revoked",
                clear_access_token=True,
            )
            raise EmailSendingError(
                "The connected Outlook account requires reauthorization.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            )

        if response.status_code == 403 or code in {"ErrorAccessDenied", "AccessDenied"}:
            self.account_repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.RECONNECT_REQUIRED,
                error_code="outlook_permission_denied",
            )
            raise EmailSendingError(
                "Microsoft Graph denied Mail.Send permission. Please reconnect your Outlook account.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            )

        if response.status_code == 429 or code in {
            "ApplicationThrottled",
            "MailboxConcurrencyLimit",
            "TooManyRequests",
        }:
            retry_after: int | None = None
            raw_retry = response.headers.get("Retry-After") if hasattr(response, "headers") else None
            if isinstance(raw_retry, str) and raw_retry.strip().isdigit():
                retry_after = max(1, min(3600, int(raw_retry.strip())))
            raise EmailSendingError(
                "Microsoft Graph throttling limit reached. Please retry shortly.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                error_code="PROVIDER_RATE_LIMIT",
                retry_after_seconds=retry_after,
            )

        if response.status_code == 400:
            raise EmailSendingError(
                message or "Outlook rejected the email request.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="PROVIDER_REJECTED",
            )

        raise EmailSendingError(
            "Outlook mail service is temporarily unavailable.",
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
                email_id: str,
            ) -> str:
                is_html = payload.body_type == EmailBodyType.HTML and payload.html_body is not None
                message_payload: dict[str, Any] = {
                    "subject": payload.subject,
                    "body": {
                        "contentType": "HTML" if is_html else "Text",
                        "content": payload.html_body if is_html else payload.text_body,
                    },
                    "toRecipients": self._recipient_entries(payload.to),
                    "ccRecipients": self._recipient_entries(payload.cc),
                    "bccRecipients": self._recipient_entries(payload.bcc),
                    "internetMessageHeaders": [
                        {"name": "X-SmartMail-Email-Id", "value": email_id}
                    ],
                }
                if attachments:
                    message_payload["attachments"] = [
                        {
                            "@odata.type": "#microsoft.graph.fileAttachment",
                            "name": item.filename,
                            "contentType": item.mime_type,
                            "contentBytes": base64.b64encode(item.content).decode("ascii"),
                        }
                        for item in attachments
                    ]

                for attempt in range(2):
                    try:
                        response = client.post(
                            self.SEND_ENDPOINT,
                            headers={
                                "Authorization": f"Bearer {token_state['token']}",
                                "Content-Type": "application/json",
                            },
                            json={"message": message_payload, "saveToSentItems": True},
                        )
                    except httpx.TimeoutException as exc:
                        raise EmailSendingError(
                            "Timed out while sending email through Outlook.",
                            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                            error_code="NETWORK_TIMEOUT",
                        ) from exc
                    except httpx.HTTPError as exc:
                        logger.warning("Microsoft Graph HTTP error (%s).", type(exc).__name__)
                        raise EmailSendingError(
                            "Unable to reach Microsoft Graph email service.",
                            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            error_code="PROVIDER_UNAVAILABLE",
                        ) from exc

                    if response.status_code in {200, 202}:
                        request_id = response.headers.get("request-id") or response.headers.get(
                            "client-request-id"
                        )
                        return request_id or f"outlook:{email_id}"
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
