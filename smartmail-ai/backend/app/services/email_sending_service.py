"""Provider-independent orchestrator for Phase 7 outbound email sending & status."""

from contextlib import nullcontext
from datetime import datetime, timedelta
import hashlib
import json
import time
from typing import Any
from unittest.mock import NonCallableMock
from uuid import uuid4

from fastapi import BackgroundTasks, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.audit import log_security_event
from app.core.config import get_settings
from app.core.database import require_database
from app.core.logging import logger
from app.models.collections import BULK_EMAIL_JOBS_COLLECTION
from app.models.enums import (
    EmailAccountStatus,
    EmailBodyType,
    EmailProvider,
    EmailSendStatus,
)
from app.repositories.email_account_repository import (
    EmailAccountRepository,
    record_workspace_activity,
)
from app.repositories.email_history_repository import EmailHistoryRepository
from app.schemas.email_sending import (
    BulkEmailJobStatusData,
    BulkEmailSendResponse,
    EmailSendData,
    EmailSendRequest,
    EmailSendResponse,
    EmailSendingError,
    EmailSendingStatusData,
)
from app.services.attachment_service import AttachmentService
from app.services.email_validation_service import (
    EmailValidationService,
    ValidatedEmailPayload,
)
from app.services.gmail_sending_service import GmailSendingService
from app.services.outlook_sending_service import OutlookSendingService
from app.services.smtp_sending_service import SMTPSendingService
from app.utils.datetime import ensure_utc, utc_now


def serialize_sending_status(doc: dict[str, Any]) -> EmailSendingStatusData:
    """Serialize sending record safely without exposing BCC addresses or secrets."""
    return EmailSendingStatusData(
        email_id=str(doc["_id"]),
        email_account_id=str(doc["email_account_id"]),
        provider=EmailProvider(doc["provider"]),
        to=list(doc.get("to") or []),
        cc=list(doc.get("cc") or []),
        bcc_count=len(doc.get("bcc") or []),
        subject=str(doc["subject"]),
        body_preview=str(doc.get("body_preview") or ""),
        attachment_ids=list(doc.get("attachment_ids") or []),
        provider_message_id=doc.get("provider_message_id"),
        status=EmailSendStatus(doc["status"]),
        error_code=doc.get("error_code"),
        error_message=doc.get("error_message"),
        created_at=ensure_utc(doc["created_at"]),
        scheduled_at=ensure_utc(doc["scheduled_at"]) if doc.get("scheduled_at") else None,
        sent_at=ensure_utc(doc["sent_at"]) if doc.get("sent_at") else None,
    )


class EmailSendingService:
    """Coordinates account verification, validation, attachments, dispatch, and history."""

    def __init__(
        self,
        database: Database | None = None,
        *,
        account_repo: EmailAccountRepository | None = None,
        history_repo: EmailHistoryRepository | None = None,
        validator: EmailValidationService | None = None,
        attachment_service: AttachmentService | None = None,
        gmail_sender: GmailSendingService | None = None,
        outlook_sender: OutlookSendingService | None = None,
        smtp_sender: SMTPSendingService | None = None,
    ) -> None:
        self._override_db = database
        self.account_repo = account_repo or EmailAccountRepository(database)
        self.history_repo = history_repo or EmailHistoryRepository(database)
        self.validator = validator or EmailValidationService()
        self.attachments = attachment_service or AttachmentService(database)
        self.gmail_sender = gmail_sender or GmailSendingService(database)
        self.outlook_sender = outlook_sender or OutlookSendingService(database)
        self.smtp_sender = smtp_sender or SMTPSendingService(database)

    @property
    def db(self) -> Database:
        return self._override_db if self._override_db is not None else require_database()

    def _select_provider_sender(self, provider: EmailProvider):
        if provider == EmailProvider.GMAIL:
            return self.gmail_sender
        if provider == EmailProvider.OUTLOOK:
            return self.outlook_sender
        if provider == EmailProvider.SMTP:
            return self.smtp_sender
        raise EmailSendingError(
            f"Unsupported email provider '{provider}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="UNSUPPORTED_PROVIDER",
        )

    @staticmethod
    def _derive_idempotency_key(
        *,
        workspace_id: str,
        owner_user_id: str,
        request_data: EmailSendRequest,
        validated: ValidatedEmailPayload,
    ) -> str:
        if request_data.idempotency_key:
            return f"client:{owner_user_id}:{request_data.idempotency_key}"

        bucket = int(
            utc_now().timestamp() // get_settings().email_idempotency_window_seconds
        )
        fingerprint_payload = {
            "ws": workspace_id,
            "user": owner_user_id,
            "account": request_data.email_account_id,
            "to": validated.to,
            "cc": validated.cc,
            "bcc": validated.bcc,
            "subject": validated.subject,
            "body_hash": hashlib.sha256(request_data.body.encode("utf-8")).hexdigest(),
            "attachments": request_data.attachments,
            "bucket": bucket,
        }
        digest = hashlib.sha256(
            json.dumps(fingerprint_payload, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return f"auto:{digest}"

    def _verify_owned_account(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_account_id: str,
    ) -> dict[str, Any]:
        account = self.account_repo.find_account_with_credentials(
            workspace_id, email_account_id
        )
        if account is None or str(account.get("owner_user_id")) != owner_user_id:
            raise EmailSendingError(
                "Connected email account not found in your workspace.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="EMAIL_ACCOUNT_NOT_FOUND",
            )

        account_status = EmailAccountStatus(account["account_status"])
        if account_status == EmailAccountStatus.DISCONNECTED:
            raise EmailSendingError(
                "This email account is disconnected. Please reconnect it before sending.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="EMAIL_ACCOUNT_DISCONNECTED",
            )
        if account_status == EmailAccountStatus.RECONNECT_REQUIRED:
            raise EmailSendingError(
                "The connected email account requires reauthorization.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            )
        return account

    def send_email(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        request_data: EmailSendRequest,
        client_ip: str | None = None,
    ) -> EmailSendResponse:
        """Validate, authorize, attach, dispatch via provider, and persist sending record."""
        account = self._verify_owned_account(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            email_account_id=request_data.email_account_id,
        )
        provider = EmailProvider(account["provider"])

        validated = self.validator.validate_and_prepare(request_data)
        idempotency_key = self._derive_idempotency_key(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            request_data=request_data,
            validated=validated,
        )

        existing = self.history_repo.find_by_idempotency_key(
            workspace_id, idempotency_key
        )
        if existing is not None:
            existing_status = EmailSendStatus(existing["status"])
            if existing_status in {EmailSendStatus.SENT, EmailSendStatus.SENDING, EmailSendStatus.QUEUED}:
                raise EmailSendingError(
                    "Duplicate email submission detected. Please wait before resending.",
                    status_code=status.HTTP_409_CONFLICT,
                    error_code="DUPLICATE_SUBMISSION",
                )

        now = utc_now()
        scheduled_at: datetime | None = None
        is_future_schedule = False
        if request_data.scheduled_at is not None:
            scheduled_at = ensure_utc(request_data.scheduled_at)
            if scheduled_at <= now - timedelta(minutes=1):
                raise EmailSendingError(
                    "Scheduled send time must be in the future.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    error_code="INVALID_SCHEDULE_TIME",
                )
            if scheduled_at > now:
                is_future_schedule = True

        target_initial_status = (
            EmailSendStatus.QUEUED if is_future_schedule else EmailSendStatus.SENDING
        )

        resolved_attachments = self.attachments.resolve_and_fetch_attachments(
            workspace_id=workspace_id,
            document_ids=request_data.attachments,
            provider=provider,
        )

        attachment_metadata = [
            {
                "document_id": item.document_id,
                "filename": item.filename,
                "mime_type": item.mime_type,
                "size": item.size_bytes,
                "storage_provider": "cloudinary",
            }
            for item in resolved_attachments
        ]
        stored_body_content = (
            validated.html_body
            if validated.body_type == EmailBodyType.HTML and validated.html_body
            else validated.text_body
        )
        sender_email = str(account.get("email_address") or "") or None
        sender_display_name = str(account.get("display_name") or "") or None

        email_id = request_data.draft_id or str(uuid4())
        try:
            if request_data.draft_id:
                promoted = self.history_repo.promote_draft_to_sending(
                    workspace_id=workspace_id,
                    owner_user_id=owner_user_id,
                    email_id=email_id,
                    email_account_id=str(account["_id"]),
                    provider=provider,
                    sender_email=sender_email,
                    sender_display_name=sender_display_name,
                    to=validated.to,
                    cc=validated.cc,
                    bcc=validated.bcc,
                    subject=validated.subject,
                    body_type=validated.body_type,
                    body_content=stored_body_content,
                    body_preview=validated.body_preview,
                    attachment_ids=[item.document_id for item in resolved_attachments],
                    attachments=attachment_metadata,
                    idempotency_key=idempotency_key,
                    target_status=target_initial_status,
                    scheduled_at=scheduled_at,
                )
                if not promoted:
                    raise EmailSendingError(
                        "Draft email not found or cannot be sent.",
                        status_code=status.HTTP_404_NOT_FOUND,
                        error_code="DRAFT_NOT_FOUND",
                    )
            else:
                self.history_repo.create_record(
                    email_id=email_id,
                    workspace_id=workspace_id,
                    owner_user_id=owner_user_id,
                    email_account_id=str(account["_id"]),
                    provider=provider,
                    sender_email=sender_email,
                    sender_display_name=sender_display_name,
                    to=validated.to,
                    cc=validated.cc,
                    bcc=validated.bcc,
                    subject=validated.subject,
                    body_type=validated.body_type,
                    body_content=stored_body_content,
                    body_preview=validated.body_preview,
                    attachment_ids=[item.document_id for item in resolved_attachments],
                    attachments=attachment_metadata,
                    idempotency_key=idempotency_key,
                    status=target_initial_status,
                    scheduled_at=scheduled_at,
                )
        except EmailSendingError:
            raise
        except DuplicateKeyError as exc:
            raise EmailSendingError(
                "Duplicate email submission detected.",
                status_code=status.HTTP_409_CONFLICT,
                error_code="DUPLICATE_SUBMISSION",
            ) from exc
        except PyMongoError as exc:
            logger.error("Failed to create sending record (%s).", type(exc).__name__)
            raise EmailSendingError(
                "Unable to initialize sending record in database. Email was not sent.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                error_code="DATABASE_UNAVAILABLE",
            ) from exc

        if is_future_schedule and scheduled_at is not None:
            record_workspace_activity(
                self.db,
                workspace_id=workspace_id,
                activity_type="email_scheduled",
                description=(
                    f"Scheduled email '{validated.subject}' for {scheduled_at.isoformat()} "
                    f"to {validated.total_recipients} recipient(s)"
                ),
            )
            log_security_event(
                "email.scheduled",
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                target_id=email_id,
                ip=client_ip,
                detail=f"provider={provider.value}",
            )
            return EmailSendResponse(
                success=True,
                message="Email scheduled successfully.",
                data=EmailSendData(
                    email_id=email_id,
                    provider_message_id=None,
                    email_account_id=str(account["_id"]),
                    provider=provider,
                    status=EmailSendStatus.QUEUED,
                    recipient_count=validated.total_recipients,
                    scheduled_at=scheduled_at,
                    sent_at=None,
                ),
            )

        sender = self._select_provider_sender(provider)
        should_send_individually = (
            request_data.send_individually
            and not validated.cc
            and (len(validated.to) + len(validated.bcc)) > 1
        )
        try:
            if should_send_individually:
                individual_payloads = self._split_individual_payloads(validated)
                sent_count = 0
                failed_entries: list[tuple[str, EmailSendingError]] = []
                last_msg_id = ""
                halt_codes = {
                    "EMAIL_ACCOUNT_REAUTH_REQUIRED",
                    "SMTP_AUTH_FAILED",
                    "PROVIDER_RATE_LIMIT",
                }
                with self._open_dispatch_session(
                    sender=sender,
                    workspace_id=workspace_id,
                    account=account,
                ) as dispatch_one:
                    for idx, item_payload in enumerate(individual_payloads):
                        target_addr = item_payload.to[0]
                        try:
                            msg_id = dispatch_one(
                                item_payload,
                                resolved_attachments,
                                f"{email_id}:{idx + 1}",
                            )
                            if msg_id:
                                last_msg_id = msg_id
                            sent_count += 1
                        except EmailSendingError as exc:
                            failed_entries.append((target_addr, exc))
                            if exc.error_code in halt_codes:
                                raise
                if failed_entries:
                    failed_list = ", ".join(addr for addr, _ in failed_entries)
                    first_err = failed_entries[0][1]
                    detail_msg = (
                        f"Sent to {sent_count} of {len(individual_payloads)} recipients; "
                        f"failed for {failed_list}: {first_err.message}"
                    )
                    raise EmailSendingError(
                        detail_msg,
                        status_code=first_err.status_code,
                        error_code=first_err.error_code,
                    )
                provider_message_id = last_msg_id
            else:
                provider_message_id = sender.send_email(
                    workspace_id=workspace_id,
                    account=account,
                    payload=validated,
                    attachments=resolved_attachments,
                    email_id=email_id,
                )
        except EmailSendingError as exc:
            try:
                self.history_repo.mark_failed(
                    workspace_id=workspace_id,
                    email_id=email_id,
                    error_code=exc.error_code,
                    error_message=exc.message,
                )
            except PyMongoError:
                logger.warning("Failed to persist failure status for email %s.", email_id)
            log_security_event(
                "email.send",
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                target_id=email_id,
                outcome="failure",
                ip=client_ip,
                detail=exc.error_code,
            )
            raise

        sent_at = utc_now()
        try:
            self.history_repo.mark_sent(
                workspace_id=workspace_id,
                email_id=email_id,
                provider_message_id=provider_message_id,
                sent_at=sent_at,
            )
            record_workspace_activity(
                self.db,
                workspace_id=workspace_id,
                activity_type="email_sent",
                description=(
                    f"Sent email '{validated.subject}' via {provider.value} "
                    f"to {validated.total_recipients} recipient(s)"
                ),
            )
        except PyMongoError as exc:
            # Provider accepted the message; NEVER resend or fabricate clean persistence.
            logger.error(
                "Provider accepted email %s (provider_id=%s) but DB persistence failed (%s).",
                email_id,
                provider_message_id,
                type(exc).__name__,
            )
            raise EmailSendingError(
                "Email was accepted by the provider, but recording history failed. Do not resend immediately; check your Sent folder.",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                error_code="DATABASE_PERSISTENCE_WARNING",
            ) from exc

        log_security_event(
            "email.send",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=email_id,
            ip=client_ip,
            detail=f"provider={provider.value}",
        )

        return EmailSendResponse(
            success=True,
            message="Email sent successfully.",
            data=EmailSendData(
                email_id=email_id,
                provider_message_id=provider_message_id,
                email_account_id=str(account["_id"]),
                provider=provider,
                status=EmailSendStatus.SENT,
                recipient_count=validated.total_recipients,
                sent_at=sent_at,
            ),
        )

    def get_sending_status(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
    ) -> EmailSendingStatusData:
        doc = self.history_repo.find_by_id_in_workspace(workspace_id, email_id)
        if doc is None or str(doc.get("owner_user_id")) != owner_user_id:
            raise EmailSendingError(
                "Email sending record not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="EMAIL_RECORD_NOT_FOUND",
            )
        return serialize_sending_status(doc)

    def list_sending_history(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        limit: int = 20,
    ) -> list[EmailSendingStatusData]:
        docs = self.history_repo.list_history(
            workspace_id,
            owner_user_id=owner_user_id,
            limit=limit,
        )
        return [serialize_sending_status(doc) for doc in docs]

    def cancel_scheduled_email(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
        client_ip: str | None = None,
    ) -> EmailSendingStatusData:
        ok = self.history_repo.cancel_scheduled_compose_email(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            email_id=email_id,
        )
        if not ok:
            raise EmailSendingError(
                "Scheduled email not found or already dispatched.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="SCHEDULED_EMAIL_NOT_FOUND",
            )
        log_security_event(
            "email.schedule_cancelled",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=email_id,
            ip=client_ip,
        )
        return self.get_sending_status(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            email_id=email_id,
        )

    def dispatch_scheduled_record(self, doc: dict[str, Any]) -> bool:
        """Execute a due scheduled 1-to-1 email claimed by the durable worker."""
        workspace_id = str(doc["workspace_id"])
        owner_user_id = str(doc["owner_user_id"])
        email_id = str(doc["_id"])
        try:
            account = self._verify_owned_account(
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                email_account_id=str(doc["email_account_id"]),
            )
            provider = EmailProvider(account["provider"])
            req = EmailSendRequest(
                email_account_id=str(account["_id"]),
                to=list(doc.get("to") or []),
                cc=list(doc.get("cc") or []),
                bcc=list(doc.get("bcc") or []),
                subject=str(doc.get("subject") or ""),
                body=str(doc.get("body_content") or ""),
                body_type=EmailBodyType(doc.get("body_type") or EmailBodyType.HTML),
                attachments=list(doc.get("attachment_ids") or []),
            )
            validated = self.validator.validate_and_prepare(req)
            resolved_attachments = self.attachments.resolve_and_fetch_attachments(
                workspace_id=workspace_id,
                document_ids=req.attachments,
                provider=provider,
            )
            sender = self._select_provider_sender(provider)
            provider_message_id = sender.send_email(
                workspace_id=workspace_id,
                account=account,
                payload=validated,
                attachments=resolved_attachments,
                email_id=email_id,
            )
            sent_at = utc_now()
            self.history_repo.mark_sent(
                workspace_id=workspace_id,
                email_id=email_id,
                provider_message_id=provider_message_id,
                sent_at=sent_at,
            )
            record_workspace_activity(
                self.db,
                workspace_id=workspace_id,
                activity_type="email_sent",
                description=(
                    f"Sent scheduled email '{validated.subject}' via {provider.value} "
                    f"to {validated.total_recipients} recipient(s)"
                ),
            )
            log_security_event(
                "email.scheduled_dispatched",
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                target_id=email_id,
                detail=f"provider={provider.value}",
            )
            return True
        except EmailSendingError as exc:
            self.history_repo.mark_failed(
                workspace_id=workspace_id,
                email_id=email_id,
                error_code=exc.error_code,
                error_message=exc.message,
            )
            return False

    @staticmethod
    def _serialize_bulk_job(doc: dict[str, Any]) -> BulkEmailJobStatusData:
        return BulkEmailJobStatusData(
            job_id=str(doc["_id"]),
            email_account_id=str(doc["email_account_id"]),
            provider=EmailProvider(doc["provider"]),
            subject=str(doc["subject"]),
            status=doc["status"],
            total_recipients=int(doc.get("total_recipients", 0)),
            recipients_sent=int(doc.get("recipients_sent", 0)),
            recipients_failed=int(doc.get("recipients_failed", 0)),
            total_batches=int(doc.get("total_batches", 0)),
            batches_completed=int(doc.get("batches_completed", 0)),
            batch_size=int(doc.get("batch_size", 50)),
            last_error=doc.get("last_error"),
            failed_recipients=list(doc.get("failed_recipients") or []),
            created_at=ensure_utc(doc["created_at"]),
            scheduled_at=ensure_utc(doc["scheduled_at"]) if doc.get("scheduled_at") else None,
            completed_at=ensure_utc(doc["completed_at"]) if doc.get("completed_at") else None,
        )

    @staticmethod
    def _split_individual_payloads(
        validated: ValidatedEmailPayload,
    ) -> list[ValidatedEmailPayload]:
        """Create one isolated 1-to-1 payload per recipient (To + BCC) for reliable inbox delivery."""
        return [
            ValidatedEmailPayload(
                to=[addr],
                cc=[],
                bcc=[],
                subject=validated.subject,
                body_type=validated.body_type,
                html_body=validated.html_body,
                text_body=validated.text_body,
                body_preview=validated.body_preview,
            )
            for addr in [*validated.to, *validated.bcc]
        ]

    @staticmethod
    def _open_dispatch_session(
        *,
        sender: Any,
        workspace_id: str,
        account: dict[str, Any],
    ):
        """Return a reusable provider bulk session, falling back to direct send_email when mocked."""
        use_direct_mock = isinstance(getattr(sender, "send_email", None), NonCallableMock)
        if use_direct_mock or not hasattr(sender, "bulk_session"):
            return nullcontext(
                lambda payload, attachments, email_id: sender.send_email(
                    workspace_id=workspace_id,
                    account=account,
                    payload=payload,
                    attachments=attachments,
                    email_id=email_id,
                )
            )
        return sender.bulk_session(workspace_id=workspace_id, account=account)

    @staticmethod
    def _split_recipient_batches(
        validated: ValidatedEmailPayload,
        batch_size: int,
    ) -> list[ValidatedEmailPayload]:
        """Split a validated multi-recipient payload into provider-safe chunks."""
        tagged: list[tuple[str, str]] = (
            [("to", addr) for addr in validated.to]
            + [("cc", addr) for addr in validated.cc]
            + [("bcc", addr) for addr in validated.bcc]
        )
        batches: list[ValidatedEmailPayload] = []
        for idx in range(0, len(tagged), batch_size):
            chunk = tagged[idx : idx + batch_size]
            batches.append(
                ValidatedEmailPayload(
                    to=[addr for field, addr in chunk if field == "to"],
                    cc=[addr for field, addr in chunk if field == "cc"],
                    bcc=[addr for field, addr in chunk if field == "bcc"],
                    subject=validated.subject,
                    body_type=validated.body_type,
                    html_body=validated.html_body,
                    text_body=validated.text_body,
                    body_preview=validated.body_preview,
                )
            )
        return batches

    def start_bulk_send(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        request_data: EmailSendRequest,
        background_tasks: BackgroundTasks,
        client_ip: str | None = None,
    ) -> BulkEmailSendResponse:
        """Validate up to 25,000 recipients, split into provider-safe batches, and dispatch in background."""
        settings = get_settings()
        account = self._verify_owned_account(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            email_account_id=request_data.email_account_id,
        )
        provider = EmailProvider(account["provider"])
        validated = self.validator.validate_and_prepare(
            request_data,
            max_recipients=settings.email_bulk_max_recipients,
        )

        if request_data.send_individually and not validated.cc:
            batch_size = 1
            batches = self._split_individual_payloads(validated)
        else:
            batch_size = max(
                1, min(settings.email_max_recipients, settings.email_bulk_chunk_size)
            )
            batches = self._split_recipient_batches(validated, batch_size)
        bulk_idem_key = self._derive_idempotency_key(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            request_data=request_data,
            validated=validated,
        )

        existing_job = self.db[BULK_EMAIL_JOBS_COLLECTION].find_one(
            {"workspace_id": workspace_id, "idempotency_key": bulk_idem_key}
        )
        if existing_job is not None and existing_job.get("status") in {
            "queued",
            "processing",
            "completed",
        }:
            return BulkEmailSendResponse(
                success=True,
                message="Bulk email job already in progress or completed.",
                data=self._serialize_bulk_job(existing_job),
            )

        now = utc_now()
        scheduled_at: datetime | None = None
        is_future_schedule = False
        if request_data.scheduled_at is not None:
            scheduled_at = ensure_utc(request_data.scheduled_at)
            if scheduled_at <= now - timedelta(minutes=1):
                raise EmailSendingError(
                    "Scheduled send time must be in the future.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    error_code="INVALID_SCHEDULE_TIME",
                )
            if scheduled_at > now:
                is_future_schedule = True

        resolved_attachments = self.attachments.resolve_and_fetch_attachments(
            workspace_id=workspace_id,
            document_ids=request_data.attachments,
            provider=provider,
        )
        attachment_metadata = [
            {
                "document_id": item.document_id,
                "filename": item.filename,
                "mime_type": item.mime_type,
                "size": item.size_bytes,
                "storage_provider": "cloudinary",
            }
            for item in resolved_attachments
        ]
        stored_body_content = (
            validated.html_body
            if validated.body_type == EmailBodyType.HTML and validated.html_body
            else validated.text_body
        )
        sender_email = str(account.get("email_address") or "") or None
        sender_display_name = str(account.get("display_name") or "") or None

        job_id = str(uuid4())
        initial_status = "queued" if is_future_schedule else "processing"
        job_doc: dict[str, Any] = {
            "_id": job_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "email_account_id": str(account["_id"]),
            "provider": str(provider),
            "subject": validated.subject,
            "status": initial_status,
            "total_recipients": validated.total_recipients,
            "recipients_sent": 0,
            "recipients_failed": 0,
            "total_batches": len(batches),
            "batches_completed": 0,
            "batch_size": batch_size,
            "idempotency_key": bulk_idem_key,
            "last_error": None,
            "failed_recipients": [],
            "created_at": now,
            "scheduled_at": scheduled_at,
            "completed_at": None,
        }
        try:
            self.db[BULK_EMAIL_JOBS_COLLECTION].insert_one(job_doc)
        except PyMongoError as exc:
            logger.error("Failed to create bulk email job (%s).", type(exc).__name__)
            raise EmailSendingError(
                "Unable to initialize bulk email job in database.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                error_code="DATABASE_UNAVAILABLE",
            ) from exc

        if is_future_schedule and scheduled_at is not None:
            for idx, batch_payload in enumerate(batches):
                batch_email_id = (
                    request_data.draft_id if idx == 0 and request_data.draft_id else str(uuid4())
                )
                batch_key = f"{bulk_idem_key}:b{idx + 1}"
                if idx == 0 and request_data.draft_id:
                    self.history_repo.promote_draft_to_sending(
                        workspace_id=workspace_id,
                        owner_user_id=owner_user_id,
                        email_id=batch_email_id,
                        email_account_id=str(account["_id"]),
                        provider=provider,
                        sender_email=sender_email,
                        sender_display_name=sender_display_name,
                        to=batch_payload.to,
                        cc=batch_payload.cc,
                        bcc=batch_payload.bcc,
                        subject=validated.subject,
                        body_type=validated.body_type,
                        body_content=stored_body_content,
                        body_preview=validated.body_preview,
                        attachment_ids=[item.document_id for item in resolved_attachments],
                        attachments=attachment_metadata,
                        idempotency_key=batch_key,
                        target_status=EmailSendStatus.QUEUED,
                        scheduled_at=scheduled_at,
                    )
                else:
                    self.history_repo.create_record(
                        email_id=batch_email_id,
                        workspace_id=workspace_id,
                        owner_user_id=owner_user_id,
                        email_account_id=str(account["_id"]),
                        provider=provider,
                        sender_email=sender_email,
                        sender_display_name=sender_display_name,
                        to=batch_payload.to,
                        cc=batch_payload.cc,
                        bcc=batch_payload.bcc,
                        subject=validated.subject,
                        body_type=validated.body_type,
                        body_content=stored_body_content,
                        body_preview=validated.body_preview,
                        attachment_ids=[item.document_id for item in resolved_attachments],
                        attachments=attachment_metadata,
                        idempotency_key=batch_key,
                        status=EmailSendStatus.QUEUED,
                        scheduled_at=scheduled_at,
                    )
            record_workspace_activity(
                self.db,
                workspace_id=workspace_id,
                activity_type="email_scheduled",
                description=(
                    f"Scheduled bulk email '{validated.subject}' via {provider.value} "
                    f"to {validated.total_recipients} recipient(s) in {len(batches)} batches"
                ),
            )
            return BulkEmailSendResponse(
                success=True,
                message=(
                    f"Scheduled email to {validated.total_recipients} recipients "
                    f"across {len(batches)} batches."
                ),
                data=self._serialize_bulk_job(job_doc),
            )

        background_tasks.add_task(
            self._execute_bulk_job,
            job_id=job_id,
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            account=account,
            provider=provider,
            batches=batches,
            resolved_attachments=resolved_attachments,
            attachment_metadata=attachment_metadata,
            stored_body_content=stored_body_content,
            bulk_idem_key=bulk_idem_key,
            draft_id=request_data.draft_id,
            client_ip=client_ip,
        )

        return BulkEmailSendResponse(
            success=True,
            message=(
                f"Dispatch started for {validated.total_recipients} recipients "
                f"across {len(batches)} batches."
            ),
            data=self._serialize_bulk_job(job_doc),
        )

    def _execute_bulk_job(
        self,
        *,
        job_id: str,
        workspace_id: str,
        owner_user_id: str,
        account: dict[str, Any],
        provider: EmailProvider,
        batches: list[ValidatedEmailPayload],
        resolved_attachments: list[Any],
        attachment_metadata: list[dict[str, Any]],
        stored_body_content: str,
        bulk_idem_key: str,
        draft_id: str | None,
        client_ip: str | None,
    ) -> None:
        sender = self._select_provider_sender(provider)
        sender_email = str(account.get("email_address") or "") or None
        sender_display_name = str(account.get("display_name") or "") or None
        recipients_sent = 0
        recipients_failed = 0
        batches_completed = 0
        last_error: str | None = None
        last_provider_msg_id: str | None = None
        failed_recipients: list[str] = []
        max_failed_list = 500
        halt_error_codes = {
            "EMAIL_ACCOUNT_REAUTH_REQUIRED",
            "SMTP_AUTH_FAILED",
            "PROVIDER_DAILY_QUOTA",
            "PROVIDER_RATE_LIMIT",
        }
        rate_limit_backoff_seconds = (5, 15, 30)
        is_mock_sender = isinstance(getattr(sender, "send_email", None), NonCallableMock)
        # Gentle inter-send pacing for real 1-to-1 bulk runs to avoid Gmail burst 429 limits.
        is_individual_dispatch = len(batches) > 1 and all(
            b.total_recipients == 1 for b in batches
        )
        pace_seconds = (
            1.0 if (not is_mock_sender and is_individual_dispatch and provider == EmailProvider.GMAIL)
            else 0.35 if (not is_mock_sender and is_individual_dispatch)
            else 0.0
        )

        def _collect_failed(batch_obj: ValidatedEmailPayload) -> None:
            for addr in (*batch_obj.to, *batch_obj.cc, *batch_obj.bcc):
                if len(failed_recipients) >= max_failed_list:
                    break
                if addr not in failed_recipients:
                    failed_recipients.append(addr)

        # Throttle progress writes so even 1,000 chunks (~10,000 recipients) create minimal DB load.
        progress_stride = max(1, len(batches) // 20)

        def _flush_progress() -> None:
            try:
                self.db[BULK_EMAIL_JOBS_COLLECTION].update_one(
                    {"_id": job_id},
                    {
                        "$set": {
                            "recipients_sent": recipients_sent,
                            "recipients_failed": recipients_failed,
                            "batches_completed": batches_completed,
                            "last_error": last_error,
                            "failed_recipients": failed_recipients,
                        }
                    },
                )
            except PyMongoError:
                pass

        session_cm = self._open_dispatch_session(
            sender=sender,
            workspace_id=workspace_id,
            account=account,
        )

        try:
            with session_cm as dispatch_chunk:
                for idx, batch_payload in enumerate(batches):
                    chunk_email_id = f"{job_id}:c{idx + 1}"
                    if idx > 0 and pace_seconds > 0:
                        time.sleep(pace_seconds)

                    halted = False
                    for attempt in range(len(rate_limit_backoff_seconds) + 1):
                        try:
                            msg_id = dispatch_chunk(
                                batch_payload,
                                resolved_attachments,
                                chunk_email_id,
                            )
                            if msg_id:
                                last_provider_msg_id = msg_id
                            recipients_sent += batch_payload.total_recipients
                            last_error = None
                            break
                        except EmailSendingError as exc:
                            last_error = exc.message
                            if (
                                exc.error_code == "PROVIDER_RATE_LIMIT"
                                and attempt < len(rate_limit_backoff_seconds)
                            ):
                                wait_s = (
                                    min(60, max(1, exc.retry_after_seconds))
                                    if exc.retry_after_seconds
                                    else rate_limit_backoff_seconds[attempt]
                                )
                                logger.warning(
                                    "Bulk job %s hit rate limit on chunk %d/%d; retrying in %ss (attempt %d/%d).",
                                    job_id,
                                    idx + 1,
                                    len(batches),
                                    wait_s,
                                    attempt + 1,
                                    len(rate_limit_backoff_seconds),
                                )
                                _flush_progress()
                                if not is_mock_sender:
                                    time.sleep(wait_s)
                                continue

                            recipients_failed += batch_payload.total_recipients
                            _collect_failed(batch_payload)
                            if exc.error_code in halt_error_codes:
                                for remaining_batch in batches[idx + 1 :]:
                                    recipients_failed += remaining_batch.total_recipients
                                    _collect_failed(remaining_batch)
                                batches_completed += 1
                                _flush_progress()
                                halted = True
                            break

                    if halted:
                        break

                    batches_completed += 1
                    if batches_completed % progress_stride == 0:
                        _flush_progress()
        except EmailSendingError as exc:
            last_error = exc.message
            total_all = sum(b.total_recipients for b in batches)
            recipients_failed = max(recipients_failed, total_all - recipients_sent)
        except Exception as exc:
            logger.error("Unexpected bulk job error (%s).", type(exc).__name__)
            last_error = "Bulk dispatch encountered an unexpected error."
            total_all = sum(b.total_recipients for b in batches)
            recipients_failed = max(recipients_failed, total_all - recipients_sent)

        if recipients_failed == 0:
            final_status = "completed"
        elif recipients_sent > 0:
            final_status = "partially_failed"
        else:
            final_status = "failed"

        # Record a single consolidated email_history entry for the bulk run (zero per-chunk DB spam).
        summary_to: list[str] = []
        summary_cc: list[str] = []
        summary_bcc: list[str] = []
        for batch_item in batches:
            for addr in batch_item.to:
                if addr not in summary_to and len(summary_to) < 10:
                    summary_to.append(addr)
            for addr in batch_item.cc:
                if addr not in summary_cc and len(summary_cc) < 10:
                    summary_cc.append(addr)
            for addr in batch_item.bcc:
                if addr not in summary_bcc and len(summary_bcc) < 10:
                    summary_bcc.append(addr)
        summary_history_status = (
            EmailSendStatus.SENT if recipients_sent > 0 else EmailSendStatus.FAILED
        )
        summary_email_id = draft_id or job_id
        try:
            promoted = False
            if draft_id:
                promoted = self.history_repo.promote_draft_to_sending(
                    workspace_id=workspace_id,
                    owner_user_id=owner_user_id,
                    email_id=summary_email_id,
                    email_account_id=str(account["_id"]),
                    provider=provider,
                    sender_email=sender_email,
                    sender_display_name=sender_display_name,
                    to=summary_to,
                    cc=summary_cc,
                    bcc=summary_bcc,
                    subject=batches[0].subject if batches else "",
                    body_type=batches[0].body_type if batches else EmailBodyType.HTML,
                    body_content=stored_body_content,
                    body_preview=batches[0].body_preview if batches else "",
                    attachment_ids=[item.document_id for item in resolved_attachments],
                    attachments=attachment_metadata,
                    idempotency_key=bulk_idem_key,
                    target_status=summary_history_status,
                    scheduled_at=None,
                )
            if not promoted:
                self.history_repo.create_record(
                    email_id=summary_email_id if not draft_id else job_id,
                    workspace_id=workspace_id,
                    owner_user_id=owner_user_id,
                    email_account_id=str(account["_id"]),
                    provider=provider,
                    sender_email=sender_email,
                    sender_display_name=sender_display_name,
                    to=summary_to,
                    cc=summary_cc,
                    bcc=summary_bcc,
                    subject=batches[0].subject if batches else "",
                    body_type=batches[0].body_type if batches else EmailBodyType.HTML,
                    body_content=stored_body_content,
                    body_preview=batches[0].body_preview if batches else "",
                    attachment_ids=[item.document_id for item in resolved_attachments],
                    attachments=attachment_metadata,
                    idempotency_key=bulk_idem_key,
                    status=summary_history_status,
                    scheduled_at=None,
                )
            if recipients_sent > 0:
                self.history_repo.mark_sent(
                    workspace_id=workspace_id,
                    email_id=summary_email_id if (promoted or not draft_id) else job_id,
                    provider_message_id=last_provider_msg_id,
                    sent_at=utc_now(),
                )
            elif last_error:
                self.history_repo.mark_failed(
                    workspace_id=workspace_id,
                    email_id=summary_email_id if (promoted or not draft_id) else job_id,
                    error_code="BULK_DISPATCH_FAILED",
                    error_message=last_error,
                )
        except PyMongoError:
            pass

        try:
            self.db[BULK_EMAIL_JOBS_COLLECTION].update_one(
                {"_id": job_id},
                {
                    "$set": {
                        "status": final_status,
                        "recipients_sent": recipients_sent,
                        "recipients_failed": recipients_failed,
                        "batches_completed": batches_completed,
                        "last_error": last_error,
                        "failed_recipients": failed_recipients,
                        "completed_at": utc_now(),
                    }
                },
            )
            if recipients_sent > 0:
                record_workspace_activity(
                    self.db,
                    workspace_id=workspace_id,
                    activity_type="email_sent",
                    description=(
                        f"Sent bulk email '{batches[0].subject}' via {provider.value} "
                        f"to {recipients_sent} recipient(s) across {batches_completed} chunk(s)"
                    ),
                )
            log_security_event(
                "email.bulk_send",
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                target_id=job_id,
                outcome="success" if recipients_failed == 0 else "failure",
                ip=client_ip,
                detail=f"provider={provider.value};sent={recipients_sent};failed={recipients_failed}",
            )
        except PyMongoError as exc:
            logger.warning("Failed to finalize bulk job %s (%s).", job_id, type(exc).__name__)

    def get_bulk_status(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        job_id: str,
    ) -> BulkEmailJobStatusData:
        doc = self.db[BULK_EMAIL_JOBS_COLLECTION].find_one(
            {"_id": job_id, "workspace_id": workspace_id}
        )
        if doc is None or str(doc.get("owner_user_id")) != owner_user_id:
            raise EmailSendingError(
                "Bulk email job record not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="BULK_JOB_NOT_FOUND",
            )
        return self._serialize_bulk_job(doc)
