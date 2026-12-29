"""Durable MongoDB-backed background engine for Bulk Email Campaign delivery."""

import asyncio
from datetime import timedelta
import random
import threading
import time
from typing import Any
from uuid import uuid4

from fastapi import status
from pymongo.database import Database

from app.core.audit import log_security_event
from app.core.config import get_settings
from app.core.database import require_database
from app.core.logging import logger
from app.models.enums import (
    CampaignErrorCategory,
    CampaignJobStatus,
    CampaignRecipientStatus,
    CampaignSendingMode,
    CampaignStatus,
    CampaignType,
    DeliveryStatus,
    EmailAccountStatus,
    EmailBodyType,
    EmailProvider,
    EmailSendStatus,
)
from app.repositories.campaign_repository import (
    CampaignDeliveryRepository,
    CampaignJobRepository,
    CampaignRecipientRepository,
    CampaignRepository,
)
from app.repositories.email_account_repository import (
    EmailAccountRepository,
    record_workspace_activity,
)
from app.repositories.email_history_repository import EmailHistoryRepository
from app.repositories.suppression_repository import SuppressionRepository
from app.schemas.email_sending import EmailSendingError
from app.services.attachment_service import AttachmentService, ResolvedAttachment
from app.services.email_validation_service import (
    ValidatedEmailPayload,
    build_body_preview,
    html_to_plain_text,
    sanitize_html_content,
)
from app.services.gmail_sending_service import GmailSendingService
from app.services.outlook_sending_service import OutlookSendingService
from app.services.personalization_service import (
    build_unsubscribe_url,
    create_unsubscribe_token,
    render_template_for_recipient,
)
from app.services.smtp_sending_service import SMTPSendingService
from app.utils.datetime import utc_now

_TRANSIENT_RETRY_CATEGORIES = {
    CampaignErrorCategory.PROVIDER_RATE_LIMIT,
    CampaignErrorCategory.PROVIDER_UNAVAILABLE,
}

_ACCOUNT_PAUSE_CATEGORIES = {
    CampaignErrorCategory.AUTH_ERROR,
    CampaignErrorCategory.TOKEN_EXPIRED,
    CampaignErrorCategory.PERMISSION_ERROR,
    CampaignErrorCategory.ATTACHMENT_ERROR,
}


def classify_sending_error(exc: EmailSendingError) -> tuple[CampaignErrorCategory, bool, bool]:
    """Map EmailSendingError into `(category, should_auto_retry, should_pause_campaign)`."""
    code = (exc.error_code or "").upper()
    if code == "EMAIL_ACCOUNT_REAUTH_REQUIRED":
        return CampaignErrorCategory.TOKEN_EXPIRED, False, True
    if code in {"SMTP_AUTH_FAILED"}:
        return CampaignErrorCategory.AUTH_ERROR, False, True
    if code in {"RATE_LIMIT_EXCEEDED", "PROVIDER_RATE_LIMIT"} or exc.status_code == 429:
        return CampaignErrorCategory.PROVIDER_RATE_LIMIT, True, False
    if code in {"PROVIDER_UNAVAILABLE", "SMTP_CONNECTION_FAILED", "SMTP_TLS_FAILED"}:
        return CampaignErrorCategory.PROVIDER_UNAVAILABLE, True, False
    if code in {"NETWORK_TIMEOUT"}:
        # Timeout delivery state is ambiguous; fail cleanly for manual inspection instead of blind retry.
        return CampaignErrorCategory.NETWORK_ERROR, False, False
    if code in {"PERMISSION_DENIED"} or exc.status_code == 403:
        return CampaignErrorCategory.PERMISSION_ERROR, False, True
    if code in {"PROVIDER_REJECTED", "INVALID_RECIPIENT"}:
        return CampaignErrorCategory.INVALID_RECIPIENT, False, False
    if "ATTACHMENT" in code:
        return CampaignErrorCategory.ATTACHMENT_ERROR, False, True
    return CampaignErrorCategory.UNKNOWN_ERROR, False, False


class BulkSendingWorker:
    """Claims durable `campaign_jobs` from MongoDB and processes recipient batches safely."""

    def __init__(
        self,
        database: Database | None = None,
        *,
        worker_id: str | None = None,
        gmail_sender: GmailSendingService | None = None,
        outlook_sender: OutlookSendingService | None = None,
        smtp_sender: SMTPSendingService | None = None,
        attachment_service: AttachmentService | None = None,
    ) -> None:
        self._override_db = database
        self.worker_id = worker_id or f"worker-{uuid4().hex[:8]}"
        self.campaign_repo = CampaignRepository(database)
        self.recipient_repo = CampaignRecipientRepository(database)
        self.delivery_repo = CampaignDeliveryRepository(database)
        self.job_repo = CampaignJobRepository(database)
        self.account_repo = EmailAccountRepository(database)
        self.history_repo = EmailHistoryRepository(database)
        self.suppression_repo = SuppressionRepository(database)
        self.attachments = attachment_service or AttachmentService(database)
        self.gmail_sender = gmail_sender or GmailSendingService(database)
        self.outlook_sender = outlook_sender or OutlookSendingService(database)
        self.smtp_sender = smtp_sender or SMTPSendingService(database)

    @property
    def db(self) -> Database:
        return self._override_db if self._override_db is not None else require_database()

    def _select_sender(self, provider: EmailProvider):
        if provider == EmailProvider.GMAIL:
            return self.gmail_sender
        if provider == EmailProvider.OUTLOOK:
            return self.outlook_sender
        if provider == EmailProvider.SMTP:
            return self.smtp_sender
        raise EmailSendingError(
            f"Unsupported provider '{provider}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="UNSUPPORTED_PROVIDER",
        )

    @staticmethod
    def _effective_rate_limit(provider: EmailProvider, requested_rpm: int) -> int:
        settings = get_settings()
        provider_cap = {
            EmailProvider.GMAIL: settings.campaign_gmail_rate_per_minute,
            EmailProvider.OUTLOOK: settings.campaign_outlook_rate_per_minute,
            EmailProvider.SMTP: settings.campaign_smtp_rate_per_minute,
        }.get(provider, settings.campaign_default_rate_per_minute)
        return max(1, min(requested_rpm, provider_cap))

    def _sync_campaign_counters(self, workspace_id: str, owner_user_id: str, campaign_id: str) -> dict[str, int]:
        counts = self.recipient_repo.get_counts(workspace_id, campaign_id)
        campaign = self.campaign_repo.find_owned_campaign(workspace_id, owner_user_id, campaign_id)
        if campaign is None:
            return counts

        total_sel = max(1, counts["selected_recipients"])
        processed_sel = counts["sent_count"] + counts["failed_count"] + counts["bounced_count"]
        progress = round(min(100.0, (processed_sel / total_sel) * 100.0), 1) if counts["selected_recipients"] > 0 else 0.0

        updates: dict[str, Any] = {
            **counts,
            "progress_percentage": progress,
        }
        cur_status = CampaignStatus(campaign["status"])
        if cur_status not in {CampaignStatus.PAUSED, CampaignStatus.CANCELLED}:
            if counts["pending_count"] == 0 and cur_status in {CampaignStatus.QUEUED, CampaignStatus.SENDING}:
                updates["completed_at"] = utc_now()
                if counts["failed_count"] == 0 and counts["sent_count"] > 0:
                    updates["status"] = str(CampaignStatus.COMPLETED)
                elif counts["sent_count"] > 0:
                    updates["status"] = str(CampaignStatus.COMPLETED_WITH_ERRORS)
                else:
                    updates["status"] = str(CampaignStatus.FAILED)

        self.campaign_repo.update_campaign_fields(workspace_id, owner_user_id, campaign_id, updates)
        return counts

    def process_campaign_batch(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        max_items: int | None = None,
        apply_pacing: bool = False,
    ) -> dict[str, Any]:
        """Process up to `max_items` due recipients for a single active campaign."""
        settings = get_settings()
        campaign = self.campaign_repo.find_owned_campaign(workspace_id, owner_user_id, campaign_id)
        if campaign is None:
            return {"processed": 0, "status": "not_found"}

        cur_status = CampaignStatus(campaign["status"])
        if cur_status in {CampaignStatus.PAUSED, CampaignStatus.CANCELLED}:
            return {"processed": 0, "status": str(cur_status)}

        # Crash/restart recovery: release any stale PROCESSING rows from terminated workers
        self.recipient_repo.reset_stale_processing(workspace_id, campaign_id)

        job = self.job_repo.find_by_campaign(workspace_id, campaign_id)
        account_id = str(campaign.get("sender_account_id") or "")
        account = self.account_repo.find_account_with_credentials(workspace_id, account_id) if account_id else None
        if (
            account is None
            or str(account.get("owner_user_id")) != owner_user_id
            or EmailAccountStatus(account["account_status"]) != EmailAccountStatus.CONNECTED
        ):
            pause_msg = "Sender email account is disconnected or requires reauthorization."
            self.campaign_repo.update_campaign_fields(
                workspace_id,
                owner_user_id,
                campaign_id,
                {"status": str(CampaignStatus.PAUSED), "pause_reason": pause_msg},
            )
            if job:
                self.job_repo.release_or_update_job(
                    workspace_id,
                    str(job["_id"]),
                    status=CampaignJobStatus.PAUSED,
                    processed_count=int(job.get("processed_count") or 0),
                    last_error=pause_msg,
                )
            return {"processed": 0, "status": str(CampaignStatus.PAUSED), "reason": pause_msg}

        provider = EmailProvider(account["provider"])
        sender = self._select_sender(provider)

        # Resolve campaign attachments once per batch
        attachment_ids: list[str] = list(campaign.get("attachment_ids") or [])
        resolved_attachments: list[ResolvedAttachment] = []
        if attachment_ids:
            try:
                resolved_attachments = self.attachments.resolve_and_fetch_attachments(
                    workspace_id=workspace_id,
                    document_ids=attachment_ids,
                    provider=provider,
                )
            except EmailSendingError as exc:
                self.campaign_repo.update_campaign_fields(
                    workspace_id,
                    owner_user_id,
                    campaign_id,
                    {"status": str(CampaignStatus.PAUSED), "pause_reason": exc.message},
                )
                if job:
                    self.job_repo.release_or_update_job(
                        workspace_id,
                        str(job["_id"]),
                        status=CampaignJobStatus.PAUSED,
                        processed_count=int(job.get("processed_count") or 0),
                        last_error=exc.message,
                    )
                return {"processed": 0, "status": str(CampaignStatus.PAUSED), "reason": exc.message}

        history_attachments = [
            {
                "document_id": item.document_id,
                "filename": item.filename,
                "mime_type": item.mime_type,
                "size": item.size_bytes,
                "storage_provider": "cloudinary",
            }
            for item in resolved_attachments
        ]

        # Move campaign to SENDING if it was QUEUED/SCHEDULED
        now = utc_now()
        if cur_status in {CampaignStatus.QUEUED, CampaignStatus.SCHEDULED}:
            self.campaign_repo.update_campaign_fields(
                workspace_id,
                owner_user_id,
                campaign_id,
                {
                    "status": str(CampaignStatus.SENDING),
                    "started_at": campaign.get("started_at") or now,
                    "pause_reason": None,
                },
            )

        batch_limit = max_items or min(
            int(campaign.get("batch_size") or settings.campaign_default_batch_size),
            settings.campaign_max_batch_size,
        )
        effective_rpm = self._effective_rate_limit(
            provider,
            int(campaign.get("rate_per_minute") or settings.campaign_default_rate_per_minute),
        )
        delay_seconds = 60.0 / float(effective_rpm) if apply_pacing and effective_rpm > 0 else 0.0

        processed_this_batch = 0
        pause_triggered_msg: str | None = None
        is_marketing = str(campaign.get("campaign_type") or CampaignType.MARKETING) == str(CampaignType.MARKETING)
        append_unsub = bool(campaign.get("unsubscribe_enabled", True)) and is_marketing
        body_format = EmailBodyType(campaign.get("body_format") or EmailBodyType.HTML)
        sending_mode = CampaignSendingMode(
            campaign.get("sending_mode") or CampaignSendingMode.INDIVIDUAL
        )

        if sending_mode == CampaignSendingMode.BCC_BULK:
            processed_this_batch, pause_triggered_msg = self._process_bcc_bulk_batch(
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                campaign=campaign,
                account=account,
                provider=provider,
                sender=sender,
                body_format=body_format,
                batch_limit=batch_limit,
                attachment_ids=attachment_ids,
                resolved_attachments=resolved_attachments,
                history_attachments=history_attachments,
            )
            counts = self._sync_campaign_counters(workspace_id, owner_user_id, campaign_id)
            updated_camp = self.campaign_repo.find_owned_campaign(workspace_id, owner_user_id, campaign_id)
            final_status = str(updated_camp["status"]) if updated_camp else str(cur_status)
            if job is not None:
                if pause_triggered_msg or final_status == str(CampaignStatus.PAUSED):
                    job_status = CampaignJobStatus.PAUSED
                elif final_status == str(CampaignStatus.CANCELLED):
                    job_status = CampaignJobStatus.CANCELLED
                elif final_status in {CampaignStatus.COMPLETED, CampaignStatus.COMPLETED_WITH_ERRORS}:
                    job_status = CampaignJobStatus.COMPLETED
                elif final_status == str(CampaignStatus.FAILED):
                    job_status = CampaignJobStatus.FAILED
                else:
                    job_status = CampaignJobStatus.QUEUED
                self.job_repo.release_or_update_job(
                    workspace_id,
                    str(job["_id"]),
                    status=job_status,
                    processed_count=counts["sent_count"] + counts["failed_count"] + counts["bounced_count"],
                    last_error=pause_triggered_msg,
                )
            return {"processed": processed_this_batch, "status": final_status, "counts": counts}

        for idx in range(batch_limit):
            # Re-verify campaign was not paused or cancelled mid-batch
            latest_camp = self.campaign_repo.find_owned_campaign(workspace_id, owner_user_id, campaign_id)
            if latest_camp is None or CampaignStatus(latest_camp["status"]) in {
                CampaignStatus.PAUSED,
                CampaignStatus.CANCELLED,
            }:
                break

            rec = self.recipient_repo.claim_next_due_recipient(
                workspace_id,
                campaign_id,
                worker_id=self.worker_id,
            )
            if rec is None:
                break

            rec_id = str(rec["_id"])
            to_email = str(rec["normalized_email"])
            now = utc_now()

            # Check live workspace suppression list right before sending
            if self.suppression_repo.is_suppressed(workspace_id, to_email):
                self.recipient_repo.update_one_in_workspace(
                    workspace_id,
                    {"_id": rec_id},
                    {
                        "$set": {
                            "status": str(CampaignRecipientStatus.SUPPRESSED),
                            "error_message": "Recipient opted out / unsubscribed.",
                            "updated_at": now,
                        }
                    },
                )
                self.delivery_repo.sync_delivery_state(
                    workspace_id=workspace_id,
                    campaign_id=campaign_id,
                    recipient_id=rec_id,
                    fields={
                        "owner_user_id": owner_user_id,
                        "recipient_email": to_email,
                        "sender_account_id": account_id,
                        "provider": str(provider),
                        "status": str(CampaignRecipientStatus.SUPPRESSED),
                        "error_message": "Recipient opted out / unsubscribed.",
                    },
                )
                processed_this_batch += 1
                continue

            # Idempotency guard: if a previous attempt already obtained a provider_message_id
            # or already recorded a SENT email_history entry, NEVER resend.
            existing_history = self.history_repo.find_by_idempotency_key(
                workspace_id, f"campaign:{campaign_id}:{rec_id}"
            )
            known_provider_id = rec.get("provider_message_id") or (
                existing_history.get("provider_message_id")
                if existing_history and str(existing_history.get("status")) == str(EmailSendStatus.SENT)
                else None
            )
            if known_provider_id:
                self.recipient_repo.update_one_in_workspace(
                    workspace_id,
                    {"_id": rec_id},
                    {
                        "$set": {
                            "status": str(CampaignRecipientStatus.SENT),
                            "delivery_status": str(DeliveryStatus.ACCEPTED),
                            "provider_message_id": known_provider_id,
                            "updated_at": now,
                        }
                    },
                )
                self.delivery_repo.sync_delivery_state(
                    workspace_id=workspace_id,
                    campaign_id=campaign_id,
                    recipient_id=rec_id,
                    fields={
                        "owner_user_id": owner_user_id,
                        "recipient_email": to_email,
                        "sender_account_id": account_id,
                        "provider": str(provider),
                        "status": str(CampaignRecipientStatus.SENT),
                        "provider_message_id": known_provider_id,
                    },
                )
                processed_this_batch += 1
                continue

            attempt_num = int(rec.get("attempt_count") or 0) + 1
            unsub_url = None
            if bool(campaign.get("unsubscribe_enabled", True)):
                tok = create_unsubscribe_token(
                    workspace_id=workspace_id,
                    email=to_email,
                    campaign_id=campaign_id,
                )
                unsub_url = build_unsubscribe_url(tok)

            rendered = render_template_for_recipient(
                subject_template=str(campaign.get("subject_template") or ""),
                body_template=str(campaign.get("body_template") or ""),
                body_format=body_format,
                recipient_data=dict(rec.get("recipient_data") or {}),
                available_placeholders=list(campaign.get("available_placeholders") or []),
                unsubscribe_url=unsub_url,
                append_unsubscribe_footer=append_unsub,
            )
            if not rendered.subject.strip() or not rendered.body.strip():
                self.recipient_repo.update_one_in_workspace(
                    workspace_id,
                    {"_id": rec_id},
                    {
                        "$set": {
                            "status": str(CampaignRecipientStatus.FAILED),
                            "attempt_count": attempt_num,
                            "error_category": str(CampaignErrorCategory.UNKNOWN_ERROR),
                            "error_message": "Rendered subject or body is empty after personalization.",
                            "last_attempt_at": now,
                            "updated_at": now,
                        }
                    },
                )
                self.delivery_repo.sync_delivery_state(
                    workspace_id=workspace_id,
                    campaign_id=campaign_id,
                    recipient_id=rec_id,
                    fields={
                        "owner_user_id": owner_user_id,
                        "recipient_email": to_email,
                        "sender_account_id": account_id,
                        "provider": str(provider),
                        "status": str(CampaignRecipientStatus.FAILED),
                        "attempt_count": attempt_num,
                        "error_category": str(CampaignErrorCategory.UNKNOWN_ERROR),
                        "error_message": "Rendered subject or body is empty after personalization.",
                        "last_attempt_at": now,
                    },
                )
                processed_this_batch += 1
                continue

            clean_html = sanitize_html_content(rendered.body) if body_format == EmailBodyType.HTML else None
            text_body = (
                html_to_plain_text(clean_html)
                if clean_html is not None
                else rendered.body.strip()
            )
            preview = build_body_preview(text_body)
            payload = ValidatedEmailPayload(
                to=[to_email],
                cc=[],
                bcc=[],
                subject=rendered.subject,
                body_type=body_format,
                html_body=clean_html,
                text_body=text_body,
                body_preview=preview,
                unsubscribe_url=unsub_url if append_unsub else None,
            )

            email_history_id = str(rec.get("email_history_id") or uuid4())
            self.recipient_repo.update_one_in_workspace(
                workspace_id,
                {"_id": rec_id},
                {
                    "$set": {
                        "status": str(CampaignRecipientStatus.SENDING),
                        "attempt_count": attempt_num,
                        "last_attempt_at": now,
                        "email_history_id": email_history_id,
                        "personalized_subject": rendered.subject,
                        "personalized_body": clean_html or text_body,
                        "personalized_body_preview": preview,
                        "updated_at": now,
                    }
                },
            )
            self.delivery_repo.sync_delivery_state(
                workspace_id=workspace_id,
                campaign_id=campaign_id,
                recipient_id=rec_id,
                fields={
                    "owner_user_id": owner_user_id,
                    "recipient_email": to_email,
                    "sender_account_id": account_id,
                    "provider": str(provider),
                    "personalized_subject": rendered.subject,
                    "status": str(CampaignRecipientStatus.SENDING),
                    "attempt_count": attempt_num,
                    "last_attempt_at": now,
                },
            )

            try:
                provider_msg_id = sender.send_email(
                    workspace_id=workspace_id,
                    account=account,
                    payload=payload,
                    attachments=resolved_attachments,
                    email_id=email_history_id,
                )
                sent_at = utc_now()
                self.recipient_repo.update_one_in_workspace(
                    workspace_id,
                    {"_id": rec_id},
                    {
                        "$set": {
                            "status": str(CampaignRecipientStatus.SENT),
                            "delivery_status": str(DeliveryStatus.ACCEPTED),
                            "provider_message_id": provider_msg_id,
                            "error_category": None,
                            "error_message": None,
                            "next_retry_at": None,
                            "sent_at": sent_at,
                            "updated_at": sent_at,
                        }
                    },
                )
                self.delivery_repo.sync_delivery_state(
                    workspace_id=workspace_id,
                    campaign_id=campaign_id,
                    recipient_id=rec_id,
                    fields={
                        "owner_user_id": owner_user_id,
                        "recipient_email": to_email,
                        "sender_account_id": account_id,
                        "provider": str(provider),
                        "personalized_subject": rendered.subject,
                        "status": str(CampaignRecipientStatus.SENT),
                        "attempt_count": attempt_num,
                        "provider_message_id": provider_msg_id,
                        "error_category": None,
                        "error_message": None,
                        "sent_at": sent_at,
                        "last_attempt_at": now,
                    },
                )
                self.history_repo.upsert_campaign_history_record(
                    email_id=email_history_id,
                    workspace_id=workspace_id,
                    owner_user_id=owner_user_id,
                    campaign_id=campaign_id,
                    campaign_name=str(campaign["campaign_name"]),
                    campaign_recipient_id=rec_id,
                    email_account_id=account_id,
                    provider=provider,
                    sender_email=account.get("email_address"),
                    sender_display_name=account.get("display_name"),
                    to_email=to_email,
                    subject=rendered.subject,
                    body_type=body_format,
                    body_content=clean_html or text_body,
                    body_preview=preview,
                    attachment_ids=attachment_ids,
                    attachments=history_attachments,
                    status=EmailSendStatus.SENT,
                    provider_message_id=provider_msg_id,
                    sent_at=sent_at,
                )
            except EmailSendingError as exc:
                err_cat, should_retry, should_pause = classify_sending_error(exc)
                max_attempts = settings.campaign_max_retry_attempts
                fail_at = utc_now()
                if should_retry and attempt_num < max_attempts:
                    base_backoff = min(300.0, float((2**attempt_num) * 15))
                    if exc.retry_after_seconds is not None:
                        base_backoff = max(base_backoff, float(exc.retry_after_seconds))
                    backoff_sec = base_backoff + random.uniform(1.0, 5.0)
                    retry_at = fail_at + timedelta(seconds=backoff_sec)
                    self.recipient_repo.update_one_in_workspace(
                        workspace_id,
                        {"_id": rec_id},
                        {
                            "$set": {
                                "status": str(CampaignRecipientStatus.QUEUED),
                                "error_category": str(err_cat),
                                "error_message": exc.message[:300],
                                "next_retry_at": retry_at,
                                "updated_at": fail_at,
                            }
                        },
                    )
                    self.delivery_repo.sync_delivery_state(
                        workspace_id=workspace_id,
                        campaign_id=campaign_id,
                        recipient_id=rec_id,
                        fields={
                            "owner_user_id": owner_user_id,
                            "recipient_email": to_email,
                            "sender_account_id": account_id,
                            "provider": str(provider),
                            "status": str(CampaignRecipientStatus.QUEUED),
                            "attempt_count": attempt_num,
                            "error_category": str(err_cat),
                            "error_message": exc.message[:300],
                            "last_attempt_at": now,
                        },
                    )
                    if exc.retry_after_seconds and exc.retry_after_seconds >= 60:
                        should_pause = True
                else:
                    self.recipient_repo.update_one_in_workspace(
                        workspace_id,
                        {"_id": rec_id},
                        {
                            "$set": {
                                "status": str(CampaignRecipientStatus.FAILED),
                                "delivery_status": str(
                                    DeliveryStatus.UNKNOWN
                                    if err_cat == CampaignErrorCategory.NETWORK_ERROR
                                    else DeliveryStatus.FAILED
                                ),
                                "error_category": str(err_cat),
                                "error_message": exc.message[:300],
                                "next_retry_at": None,
                                "updated_at": fail_at,
                            }
                        },
                    )
                    self.delivery_repo.sync_delivery_state(
                        workspace_id=workspace_id,
                        campaign_id=campaign_id,
                        recipient_id=rec_id,
                        fields={
                            "owner_user_id": owner_user_id,
                            "recipient_email": to_email,
                            "sender_account_id": account_id,
                            "provider": str(provider),
                            "status": str(CampaignRecipientStatus.FAILED),
                            "attempt_count": attempt_num,
                            "error_category": str(err_cat),
                            "error_message": exc.message[:300],
                            "last_attempt_at": now,
                        },
                    )
                    self.history_repo.upsert_campaign_history_record(
                        email_id=email_history_id,
                        workspace_id=workspace_id,
                        owner_user_id=owner_user_id,
                        campaign_id=campaign_id,
                        campaign_name=str(campaign["campaign_name"]),
                        campaign_recipient_id=rec_id,
                        email_account_id=account_id,
                        provider=provider,
                        sender_email=account.get("email_address"),
                        sender_display_name=account.get("display_name"),
                        to_email=to_email,
                        subject=rendered.subject,
                        body_type=body_format,
                        body_content=clean_html or text_body,
                        body_preview=preview,
                        attachment_ids=attachment_ids,
                        attachments=history_attachments,
                        status=EmailSendStatus.FAILED,
                        error_code=exc.error_code,
                        error_message=exc.message,
                    )
                if should_pause:
                    pause_triggered_msg = exc.message
                    self.campaign_repo.update_campaign_fields(
                        workspace_id,
                        owner_user_id,
                        campaign_id,
                        {"status": str(CampaignStatus.PAUSED), "pause_reason": pause_triggered_msg},
                    )
                    processed_this_batch += 1
                    break

            processed_this_batch += 1
            if delay_seconds > 0 and idx < batch_limit - 1:
                time.sleep(delay_seconds)

        counts = self._sync_campaign_counters(workspace_id, owner_user_id, campaign_id)
        updated_camp = self.campaign_repo.find_owned_campaign(workspace_id, owner_user_id, campaign_id)
        final_status = str(updated_camp["status"]) if updated_camp else str(cur_status)

        if job is not None:
            if pause_triggered_msg or final_status == str(CampaignStatus.PAUSED):
                job_status = CampaignJobStatus.PAUSED
            elif final_status == str(CampaignStatus.CANCELLED):
                job_status = CampaignJobStatus.CANCELLED
            elif final_status in {CampaignStatus.COMPLETED, CampaignStatus.COMPLETED_WITH_ERRORS}:
                job_status = CampaignJobStatus.COMPLETED
            elif final_status == str(CampaignStatus.FAILED):
                job_status = CampaignJobStatus.FAILED
            else:
                job_status = CampaignJobStatus.QUEUED

            self.job_repo.release_or_update_job(
                workspace_id,
                str(job["_id"]),
                status=job_status,
                processed_count=counts["sent_count"] + counts["failed_count"] + counts["bounced_count"],
                last_error=pause_triggered_msg,
            )

        if processed_this_batch > 0:
            record_workspace_activity(
                self.db,
                workspace_id=workspace_id,
                activity_type="campaign.batch_processed",
                description=f"Processed {processed_this_batch} recipient(s) for campaign '{campaign['campaign_name']}'.",
            )
            log_security_event(
                "campaign.batch_processed",
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                target_id=campaign_id,
                detail=f"processed={processed_this_batch};status={final_status}",
            )

        return {"processed": processed_this_batch, "status": final_status, "counts": counts}

    def _process_bcc_bulk_batch(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign: dict[str, Any],
        account: dict[str, Any],
        provider: EmailProvider,
        sender: Any,
        body_format: EmailBodyType,
        batch_limit: int,
        attachment_ids: list[str],
        resolved_attachments: list[ResolvedAttachment],
        history_attachments: list[dict[str, Any]],
    ) -> tuple[int, str | None]:
        """Dispatch a BCC bulk batch (only when `sending_mode == bcc_bulk`)."""
        campaign_id = str(campaign["_id"])
        account_id = str(account["_id"])
        sender_email = str(account.get("email_address") or "")
        claimed: list[dict[str, Any]] = []
        processed = 0

        for _ in range(batch_limit):
            rec = self.recipient_repo.claim_next_due_recipient(
                workspace_id,
                campaign_id,
                worker_id=self.worker_id,
            )
            if rec is None:
                break
            rec_id = str(rec["_id"])
            to_email = str(rec["normalized_email"])
            now = utc_now()
            if self.suppression_repo.is_suppressed(workspace_id, to_email):
                self.recipient_repo.update_one_in_workspace(
                    workspace_id,
                    {"_id": rec_id},
                    {"$set": {"status": str(CampaignRecipientStatus.SUPPRESSED), "updated_at": now}},
                )
                processed += 1
                continue
            if rec.get("provider_message_id"):
                self.recipient_repo.update_one_in_workspace(
                    workspace_id,
                    {"_id": rec_id},
                    {"$set": {"status": str(CampaignRecipientStatus.SENT), "updated_at": now}},
                )
                processed += 1
                continue
            claimed.append(rec)

        if not claimed:
            return processed, None

        rendered = render_template_for_recipient(
            subject_template=str(campaign.get("subject_template") or ""),
            body_template=str(campaign.get("body_template") or ""),
            body_format=body_format,
            recipient_data={},
            available_placeholders=list(campaign.get("available_placeholders") or []),
            unsubscribe_url=None,
            append_unsubscribe_footer=False,
        )
        clean_html = sanitize_html_content(rendered.body) if body_format == EmailBodyType.HTML else None
        text_body = html_to_plain_text(clean_html) if clean_html is not None else rendered.body.strip()
        preview = build_body_preview(text_body)
        bcc_emails = [str(r["normalized_email"]) for r in claimed]
        payload = ValidatedEmailPayload(
            to=[sender_email] if sender_email else [],
            cc=[],
            bcc=bcc_emails,
            subject=rendered.subject or str(campaign["campaign_name"]),
            body_type=body_format,
            html_body=clean_html,
            text_body=text_body,
            body_preview=preview,
        )
        batch_history_id = str(uuid4())
        pause_msg: str | None = None
        try:
            provider_msg_id = sender.send_email(
                workspace_id=workspace_id,
                account=account,
                payload=payload,
                attachments=resolved_attachments,
                email_id=batch_history_id,
            )
            sent_at = utc_now()
            for rec in claimed:
                rec_id = str(rec["_id"])
                to_email = str(rec["normalized_email"])
                hist_id = str(rec.get("email_history_id") or uuid4())
                attempt_num = int(rec.get("attempt_count") or 0) + 1
                self.recipient_repo.update_one_in_workspace(
                    workspace_id,
                    {"_id": rec_id},
                    {
                        "$set": {
                            "status": str(CampaignRecipientStatus.SENT),
                            "delivery_status": str(DeliveryStatus.ACCEPTED),
                            "provider_message_id": provider_msg_id,
                            "attempt_count": attempt_num,
                            "sent_at": sent_at,
                            "last_attempt_at": sent_at,
                            "updated_at": sent_at,
                        }
                    },
                )
                self.delivery_repo.sync_delivery_state(
                    workspace_id=workspace_id,
                    campaign_id=campaign_id,
                    recipient_id=rec_id,
                    fields={
                        "owner_user_id": owner_user_id,
                        "recipient_email": to_email,
                        "sender_account_id": account_id,
                        "provider": str(provider),
                        "status": str(CampaignRecipientStatus.SENT),
                        "attempt_count": attempt_num,
                        "provider_message_id": provider_msg_id,
                        "sent_at": sent_at,
                    },
                )
                self.history_repo.upsert_campaign_history_record(
                    email_id=hist_id,
                    workspace_id=workspace_id,
                    owner_user_id=owner_user_id,
                    campaign_id=campaign_id,
                    campaign_name=str(campaign["campaign_name"]),
                    campaign_recipient_id=rec_id,
                    email_account_id=account_id,
                    provider=provider,
                    sender_email=account.get("email_address"),
                    sender_display_name=account.get("display_name"),
                    to_email=to_email,
                    subject=payload.subject,
                    body_type=body_format,
                    body_content=clean_html or text_body,
                    body_preview=preview,
                    attachment_ids=attachment_ids,
                    attachments=history_attachments,
                    status=EmailSendStatus.SENT,
                    provider_message_id=provider_msg_id,
                    sent_at=sent_at,
                )
                processed += 1
        except EmailSendingError as exc:
            err_cat, _, should_pause = classify_sending_error(exc)
            fail_at = utc_now()
            for rec in claimed:
                rec_id = str(rec["_id"])
                attempt_num = int(rec.get("attempt_count") or 0) + 1
                self.recipient_repo.update_one_in_workspace(
                    workspace_id,
                    {"_id": rec_id},
                    {
                        "$set": {
                            "status": str(CampaignRecipientStatus.FAILED),
                            "attempt_count": attempt_num,
                            "error_category": str(err_cat),
                            "error_message": exc.message[:300],
                            "last_attempt_at": fail_at,
                            "updated_at": fail_at,
                        }
                    },
                )
                processed += 1
            if should_pause:
                pause_msg = exc.message
                self.campaign_repo.update_campaign_fields(
                    workspace_id,
                    owner_user_id,
                    campaign_id,
                    {"status": str(CampaignStatus.PAUSED), "pause_reason": pause_msg},
                )
        return processed, pause_msg

    def run_single_tick(self, *, apply_pacing: bool = True) -> dict[str, Any] | None:
        """Claim one due campaign job OR scheduled 1-to-1 email from MongoDB and dispatch it."""
        # First check any due scheduled 1-to-1 email in email_history
        due_compose = self.history_repo.claim_due_scheduled_compose_email(worker_id=self.worker_id)
        if due_compose is not None:
            from app.services.email_sending_service import EmailSendingService

            sender_svc = EmailSendingService(
                self._override_db,
                gmail_sender=self.gmail_sender,
                outlook_sender=self.outlook_sender,
                smtp_sender=self.smtp_sender,
                attachment_service=self.attachments,
            )
            ok = sender_svc.dispatch_scheduled_record(due_compose)
            return {"processed": 1, "kind": "scheduled_compose", "sent": ok}

        settings = get_settings()
        lease_until = utc_now() + timedelta(seconds=settings.campaign_job_lease_seconds)
        job = self.job_repo.claim_next_due_job(worker_id=self.worker_id, lease_expires_at=lease_until)
        if job is None:
            return None
        return self.process_campaign_batch(
            workspace_id=str(job["workspace_id"]),
            owner_user_id=str(job["owner_user_id"]),
            campaign_id=str(job["campaign_id"]),
            apply_pacing=apply_pacing,
        )


class CampaignWorkerRunner:
    """Lifecycle-managed daemon loop polling MongoDB `campaign_jobs`."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="smartmail-campaign-worker")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        settings = get_settings()
        poll = max(0.5, float(settings.campaign_worker_poll_seconds))
        while not self._stop_event.is_set():
            try:
                # Run blocking provider I/O inside worker thread without blocking FastAPI event loop
                result = await asyncio.to_thread(self._tick_safe)
                if result is None:
                    await asyncio.sleep(poll)
                else:
                    await asyncio.sleep(0.1)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                details = getattr(exc, "details", None)
                errmsg = details.get("errmsg") if isinstance(details, dict) else None
                code = getattr(exc, "code", None)
                extra = f" code={code} {errmsg}" if (code is not None or errmsg) else ""
                logger.warning("Campaign worker tick error (%s%s).", type(exc).__name__, extra)
                await asyncio.sleep(poll)

    @staticmethod
    def _tick_safe() -> dict[str, Any] | None:
        from app.core.database import db_manager

        if db_manager.get_database() is None:
            return None
        worker = BulkSendingWorker()
        return worker.run_single_tick(apply_pacing=True)


campaign_worker_runner = CampaignWorkerRunner()
