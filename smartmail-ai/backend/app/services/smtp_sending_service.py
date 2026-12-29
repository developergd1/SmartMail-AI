"""Custom SMTP email sending service reusing Phase 4 encrypted credentials."""

from contextlib import contextmanager
import smtplib
import socket
import ssl
from typing import Any, Callable, Iterator

from fastapi import status
from pymongo.database import Database

from app.core.encryption import CredentialEncryptionError, decrypt_credential
from app.core.logging import logger
from app.models.enums import EmailAccountStatus, EmailProvider, SmtpEncryptionType
from app.repositories.email_account_repository import EmailAccountRepository
from app.schemas.email_sending import EmailSendingError
from app.services.attachment_service import ResolvedAttachment
from app.services.email_validation_service import ValidatedEmailPayload, build_mime_message


class SMTPSendingService:
    """Dispatches emails over verified TLS/STARTTLS SMTP connections."""

    def __init__(self, database: Database | None = None) -> None:
        self.account_repo = EmailAccountRepository(database)

    def send_email(
        self,
        *,
        workspace_id: str,
        account: dict[str, Any],
        payload: ValidatedEmailPayload,
        attachments: list[ResolvedAttachment],
        email_id: str,
    ) -> str:
        """Connect with strict TLS verification, authenticate, send email, and return Message-ID."""
        _ = email_id
        account_id = str(account["_id"])
        encrypted_pw = account.get("encrypted_smtp_password")
        if not encrypted_pw:
            self.account_repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.RECONNECT_REQUIRED,
                error_code="missing_credentials",
            )
            raise EmailSendingError(
                "SMTP credentials are missing. Please reconnect this account.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            )

        try:
            raw_password = decrypt_credential(
                encrypted_pw,
                workspace_id=workspace_id,
                provider=str(EmailProvider.SMTP),
            )
        except CredentialEncryptionError as exc:
            self.account_repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.RECONNECT_REQUIRED,
                error_code="decryption_failed",
            )
            raise EmailSendingError(
                "Unable to unlock stored SMTP credentials. Please reconnect this account.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            ) from exc

        sender_email = str(account["email_address"])
        # Omit Bcc header from MIME so SMTP recipients in To/CC never see BCC addresses.
        mime_message = build_mime_message(
            sender_email=sender_email,
            sender_name=account.get("display_name"),
            payload=payload,
            attachments=attachments,
            include_bcc_header=False,
        )
        all_recipients = [*payload.to, *payload.cc, *payload.bcc]

        host = str(account["smtp_host"])
        port = int(account["smtp_port"])
        username = str(account["smtp_username"])
        encryption = SmtpEncryptionType(account["smtp_encryption"])
        tls_context = ssl.create_default_context()

        server: smtplib.SMTP | None = None
        try:
            if encryption == SmtpEncryptionType.SSL_TLS:
                server = smtplib.SMTP_SSL(
                    host=host,
                    port=port,
                    timeout=15.0,
                    context=tls_context,
                )
                server.ehlo()
            else:
                server = smtplib.SMTP(host=host, port=port, timeout=15.0)
                server.ehlo()
                server.starttls(context=tls_context)
                server.ehlo()

            server.login(username, raw_password)
            refused = server.send_message(
                mime_message,
                from_addr=sender_email,
                to_addrs=all_recipients,
            )
            if refused:
                raise EmailSendingError(
                    "SMTP server rejected one or more recipient addresses.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    error_code="PROVIDER_REJECTED",
                )
            return str(mime_message["Message-ID"] or "")
        except EmailSendingError:
            raise
        except smtplib.SMTPAuthenticationError as exc:
            self.account_repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.CONNECTION_FAILED,
                error_code="smtp_auth_failed",
            )
            raise EmailSendingError(
                "SMTP authentication failed. Verify your SMTP credentials.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="SMTP_AUTH_FAILED",
            ) from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise EmailSendingError(
                "SMTP server refused the recipient address(es).",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="PROVIDER_REJECTED",
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise EmailSendingError(
                "Connection to the SMTP server timed out.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                error_code="NETWORK_TIMEOUT",
            ) from exc
        except ssl.SSLError as exc:
            raise EmailSendingError(
                "SMTP TLS/SSL certificate verification or handshake failed.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="SMTP_TLS_FAILED",
            ) from exc
        except (socket.gaierror, smtplib.SMTPException, OSError) as exc:
            logger.warning("SMTP send failed (%s).", type(exc).__name__)
            raise EmailSendingError(
                "Unable to deliver message to SMTP server.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="PROVIDER_UNAVAILABLE",
            ) from exc
        finally:
            if server is not None:
                try:
                    server.quit()
                except Exception:
                    try:
                        server.close()
                    except Exception:
                        pass

    @contextmanager
    def bulk_session(
        self,
        *,
        workspace_id: str,
        account: dict[str, Any],
    ) -> Iterator[Callable[[ValidatedEmailPayload, list[ResolvedAttachment], str], str]]:
        """Reuse a single authenticated TLS/STARTTLS SMTP connection across sequential bulk chunks."""
        account_id = str(account["_id"])
        encrypted_pw = account.get("encrypted_smtp_password")
        if not encrypted_pw:
            self.account_repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.RECONNECT_REQUIRED,
                error_code="missing_credentials",
            )
            raise EmailSendingError(
                "SMTP credentials are missing. Please reconnect this account.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            )

        try:
            raw_password = decrypt_credential(
                encrypted_pw,
                workspace_id=workspace_id,
                provider=str(EmailProvider.SMTP),
            )
        except CredentialEncryptionError as exc:
            self.account_repo.update_status(
                workspace_id=workspace_id,
                account_id=account_id,
                status=EmailAccountStatus.RECONNECT_REQUIRED,
                error_code="decryption_failed",
            )
            raise EmailSendingError(
                "Unable to unlock stored SMTP credentials. Please reconnect this account.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            ) from exc

        sender_email = str(account["email_address"])
        sender_name = account.get("display_name")
        host = str(account["smtp_host"])
        port = int(account["smtp_port"])
        username = str(account["smtp_username"])
        encryption = SmtpEncryptionType(account["smtp_encryption"])
        tls_context = ssl.create_default_context()
        state: dict[str, smtplib.SMTP | None] = {"server": None}

        def _connect() -> smtplib.SMTP:
            if encryption == SmtpEncryptionType.SSL_TLS:
                srv: smtplib.SMTP = smtplib.SMTP_SSL(
                    host=host, port=port, timeout=20.0, context=tls_context
                )
                srv.ehlo()
            else:
                srv = smtplib.SMTP(host=host, port=port, timeout=20.0)
                srv.ehlo()
                srv.starttls(context=tls_context)
                srv.ehlo()
            srv.login(username, raw_password)
            state["server"] = srv
            return srv

        def _close() -> None:
            srv = state["server"]
            state["server"] = None
            if srv is not None:
                try:
                    srv.quit()
                except Exception:
                    try:
                        srv.close()
                    except Exception:
                        pass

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
                include_bcc_header=False,
            )
            all_recipients = [*payload.to, *payload.cc, *payload.bcc]
            for attempt in range(2):
                try:
                    srv = state["server"] or _connect()
                    refused = srv.send_message(
                        mime_message,
                        from_addr=sender_email,
                        to_addrs=all_recipients,
                    )
                    if refused:
                        raise EmailSendingError(
                            "SMTP server rejected one or more recipient addresses.",
                            status_code=status.HTTP_400_BAD_REQUEST,
                            error_code="PROVIDER_REJECTED",
                        )
                    return str(mime_message["Message-ID"] or "")
                except smtplib.SMTPServerDisconnected:
                    _close()
                    if attempt == 0:
                        continue
                    raise EmailSendingError(
                        "SMTP server disconnected during bulk delivery.",
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        error_code="PROVIDER_UNAVAILABLE",
                    )
                except EmailSendingError:
                    raise
                except smtplib.SMTPAuthenticationError as exc:
                    _close()
                    self.account_repo.update_status(
                        workspace_id=workspace_id,
                        account_id=account_id,
                        status=EmailAccountStatus.CONNECTION_FAILED,
                        error_code="smtp_auth_failed",
                    )
                    raise EmailSendingError(
                        "SMTP authentication failed. Verify your SMTP credentials.",
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        error_code="SMTP_AUTH_FAILED",
                    ) from exc
                except smtplib.SMTPRecipientsRefused as exc:
                    raise EmailSendingError(
                        "SMTP server refused the recipient address(es).",
                        status_code=status.HTTP_400_BAD_REQUEST,
                        error_code="PROVIDER_REJECTED",
                    ) from exc
                except (TimeoutError, socket.timeout) as exc:
                    _close()
                    raise EmailSendingError(
                        "Connection to the SMTP server timed out.",
                        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                        error_code="NETWORK_TIMEOUT",
                    ) from exc
                except ssl.SSLError as exc:
                    _close()
                    raise EmailSendingError(
                        "SMTP TLS/SSL certificate verification or handshake failed.",
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        error_code="SMTP_TLS_FAILED",
                    ) from exc
                except (socket.gaierror, smtplib.SMTPException, OSError) as exc:
                    _close()
                    logger.warning("SMTP bulk chunk failed (%s).", type(exc).__name__)
                    raise EmailSendingError(
                        "Unable to deliver message to SMTP server.",
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        error_code="PROVIDER_UNAVAILABLE",
                    ) from exc
            return ""

        try:
            yield _send_chunk
        finally:
            _close()
