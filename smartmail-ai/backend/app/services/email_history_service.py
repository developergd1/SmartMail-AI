"""Workspace-isolated service for Phase 8 Email History, Drafts, and Delivery Status."""

from datetime import datetime
from typing import Any
from uuid import uuid4

from fastapi import status
from pymongo.database import Database

from app.core.audit import log_security_event
from app.core.database import require_database
from app.models.enums import (
    DeliveryStatus,
    EmailBodyType,
    EmailProvider,
    EmailSendStatus,
)
from app.repositories.document_repository import DocumentRepository
from app.repositories.email_account_repository import (
    EmailAccountRepository,
    record_workspace_activity,
)
from app.repositories.email_history_repository import EmailHistoryRepository
from app.schemas.email_history import (
    DraftSaveRequest,
    EmailAttachmentDetail,
    EmailDeliveryInfo,
    EmailHistoryDetailItem,
    EmailHistoryListItem,
    EmailHistoryPagination,
    EmailHistorySummaryCounts,
)
from app.schemas.email_sending import EmailSendingError
from app.services.email_validation_service import (
    EmailValidationService,
    assert_no_header_injection,
    build_body_preview,
    html_to_plain_text,
    sanitize_html_content,
)
from app.utils.datetime import ensure_utc, utc_now


def _build_delivery_info(doc: dict[str, Any]) -> EmailDeliveryInfo:
    raw = doc.get("delivery")
    if isinstance(raw, dict):
        return EmailDeliveryInfo(
            status=DeliveryStatus(raw.get("status") or DeliveryStatus.UNKNOWN),
            last_checked_at=ensure_utc(raw["last_checked_at"])
            if raw.get("last_checked_at")
            else None,
            delivered_at=ensure_utc(raw["delivered_at"])
            if raw.get("delivered_at")
            else None,
            bounced_at=ensure_utc(raw["bounced_at"])
            if raw.get("bounced_at")
            else None,
            failure_reason=raw.get("failure_reason"),
        )

    rec_status = EmailSendStatus(doc["status"])
    if rec_status == EmailSendStatus.SENT:
        return EmailDeliveryInfo(
            status=DeliveryStatus.ACCEPTED,
            last_checked_at=ensure_utc(doc["sent_at"]) if doc.get("sent_at") else None,
        )
    if rec_status == EmailSendStatus.FAILED:
        return EmailDeliveryInfo(
            status=DeliveryStatus.FAILED,
            failure_reason=doc.get("error_message"),
        )
    return EmailDeliveryInfo(status=DeliveryStatus.UNKNOWN)


def _build_attachment_list(doc: dict[str, Any]) -> list[EmailAttachmentDetail]:
    raw_items = doc.get("attachments") or []
    if raw_items:
        return [
            EmailAttachmentDetail(
                document_id=str(item["document_id"]),
                filename=str(item["filename"]),
                mime_type=str(item.get("mime_type") or "application/octet-stream"),
                size=int(item.get("size") or 0),
                storage_provider=str(item.get("storage_provider") or "cloudinary"),
            )
            for item in raw_items
        ]
    return [
        EmailAttachmentDetail(
            document_id=str(doc_id),
            filename=str(doc_id),
            mime_type="application/octet-stream",
            size=0,
            storage_provider="cloudinary",
        )
        for doc_id in (doc.get("attachment_ids") or [])
    ]


def serialize_history_list_item(doc: dict[str, Any]) -> EmailHistoryListItem:
    """Serialize an email history document for list views (never exposes BCC list)."""
    attachments = _build_attachment_list(doc)
    return EmailHistoryListItem(
        email_id=str(doc["_id"]),
        email_account_id=doc.get("email_account_id"),
        provider=EmailProvider(doc["provider"]) if doc.get("provider") else None,
        sender_email=doc.get("sender_email"),
        sender_display_name=doc.get("sender_display_name"),
        to=list(doc.get("to") or []),
        cc=list(doc.get("cc") or []),
        bcc_count=len(doc.get("bcc") or []),
        subject=str(doc.get("subject") or ""),
        body_preview=str(doc.get("body_preview") or ""),
        body_type=EmailBodyType(doc.get("body_type") or EmailBodyType.HTML),
        attachment_count=len(attachments),
        attachments=attachments,
        provider_message_id=doc.get("provider_message_id"),
        status=EmailSendStatus(doc["status"]),
        delivery=_build_delivery_info(doc),
        source=str(doc.get("source") or ("campaign" if doc.get("campaign_id") else "compose")),
        campaign_id=doc.get("campaign_id"),
        campaign_name=doc.get("campaign_name"),
        error_code=doc.get("error_code"),
        error_message=doc.get("error_message"),
        created_at=ensure_utc(doc["created_at"]),
        updated_at=ensure_utc(doc.get("updated_at") or doc["created_at"]),
        sent_at=ensure_utc(doc["sent_at"]) if doc.get("sent_at") else None,
    )


def serialize_history_detail_item(doc: dict[str, Any]) -> EmailHistoryDetailItem:
    """Serialize detail view; includes `bcc` only on editable drafts owned by sender."""
    base = serialize_history_list_item(doc)
    is_draft = base.status == EmailSendStatus.DRAFT
    return EmailHistoryDetailItem(
        **base.model_dump(),
        body_content=str(doc.get("body_content") or doc.get("body_preview") or ""),
        bcc=list(doc.get("bcc") or []) if is_draft else None,
    )


class EmailHistoryService:
    """Coordinates listing, searching, filtering, drafts, details, and deletion."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database
        self.repo = EmailHistoryRepository(database)
        self.account_repo = EmailAccountRepository(database)
        self.doc_repo = DocumentRepository(database)

    @property
    def db(self) -> Database:
        return self._override_db if self._override_db is not None else require_database()

    def list_history(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        page: int = 1,
        limit: int = 10,
        search: str | None = None,
        status_filter: str = "all",
        provider_filter: str = "all",
        source_filter: str = "all",
        campaign_id: str | None = None,
        email_account_id: str | None = None,
        has_attachments: bool | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> EmailHistoryPagination:
        docs, total, total_pages = self.repo.list_paginated_history(
            workspace_id,
            owner_user_id=owner_user_id,
            page=page,
            limit=limit,
            search=search,
            status_filter=status_filter,
            provider_filter=provider_filter,
            source_filter=source_filter,
            campaign_id=campaign_id,
            email_account_id=email_account_id,
            has_attachments=has_attachments,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        counts = self.get_summary(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
        )
        return EmailHistoryPagination(
            items=[serialize_history_list_item(doc) for doc in docs],
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
            counts=counts,
        )

    def get_summary(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
    ) -> EmailHistorySummaryCounts:
        raw = self.repo.get_summary_counts(
            workspace_id,
            owner_user_id=owner_user_id,
        )
        return EmailHistorySummaryCounts(**raw)

    def get_detail(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
    ) -> EmailHistoryDetailItem:
        doc = self.repo.find_by_id_in_workspace(workspace_id, email_id)
        if doc is None or str(doc.get("owner_user_id")) != owner_user_id:
            raise EmailSendingError(
                "Email history record not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="EMAIL_RECORD_NOT_FOUND",
            )
        return serialize_history_detail_item(doc)

    def _prepare_draft_fields(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        payload: DraftSaveRequest,
    ) -> dict[str, Any]:
        account_id: str | None = None
        provider: EmailProvider | None = None
        sender_email: str | None = None
        sender_display_name: str | None = None

        if payload.email_account_id:
            account = self.account_repo.find_account_public(
                workspace_id, payload.email_account_id
            )
            if account is None or str(account.get("owner_user_id")) != owner_user_id:
                raise EmailSendingError(
                    "Connected email account not found in your workspace.",
                    status_code=status.HTTP_404_NOT_FOUND,
                    error_code="EMAIL_ACCOUNT_NOT_FOUND",
                )
            account_id = str(account["_id"])
            provider = EmailProvider(account["provider"])
            sender_email = str(account.get("email_address") or "") or None
            sender_display_name = str(account.get("display_name") or "") or None

        seen: set[str] = set()
        to_list = EmailValidationService._validate_address_list(
            payload.to, field_name="to", already_seen=seen
        )
        cc_list = EmailValidationService._validate_address_list(
            payload.cc, field_name="cc", already_seen=seen
        )
        bcc_list = EmailValidationService._validate_address_list(
            payload.bcc, field_name="bcc", already_seen=seen
        )

        subject = assert_no_header_injection(payload.subject, "subject")

        if payload.body_type == EmailBodyType.HTML:
            body_content = sanitize_html_content(payload.body) if payload.body.strip() else ""
            preview = build_body_preview(html_to_plain_text(body_content)) if body_content else ""
        else:
            body_content = payload.body.replace("\x00", "").strip()
            preview = build_body_preview(body_content) if body_content else ""

        attachments_meta: list[dict[str, Any]] = []
        attachment_ids: list[str] = []
        if payload.attachments:
            docs = self.doc_repo.find_available_by_ids_in_workspace(
                workspace_id, payload.attachments
            )
            by_id = {str(d["_id"]): d for d in docs}
            missing = [doc_id for doc_id in payload.attachments if doc_id not in by_id]
            if missing:
                raise EmailSendingError(
                    "One or more selected attachments are unavailable or do not belong to your workspace.",
                    status_code=status.HTTP_403_FORBIDDEN,
                    error_code="ATTACHMENT_ACCESS_DENIED",
                )
            for doc_id in payload.attachments:
                doc = by_id[doc_id]
                attachment_ids.append(doc_id)
                attachments_meta.append(
                    {
                        "document_id": doc_id,
                        "filename": str(doc["original_filename"]),
                        "mime_type": str(doc.get("mime_type") or "application/octet-stream"),
                        "size": int(doc.get("file_size") or 0),
                        "storage_provider": "cloudinary",
                    }
                )

        if not subject and not body_content and not to_list and not cc_list and not bcc_list and not attachment_ids:
            raise EmailSendingError(
                "Draft cannot be completely empty. Add a recipient, subject, message, or attachment.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="EMPTY_DRAFT",
            )

        return {
            "email_account_id": account_id,
            "provider": provider,
            "sender_email": sender_email,
            "sender_display_name": sender_display_name,
            "to": to_list,
            "cc": cc_list,
            "bcc": bcc_list,
            "subject": subject or "(No Subject)",
            "body_type": payload.body_type,
            "body_content": body_content,
            "body_preview": preview,
            "attachment_ids": attachment_ids,
            "attachments": attachments_meta,
        }

    def create_draft(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        payload: DraftSaveRequest,
        client_ip: str | None = None,
    ) -> EmailHistoryDetailItem:
        fields = self._prepare_draft_fields(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            payload=payload,
        )
        draft_id = str(uuid4())
        doc = self.repo.create_draft(
            email_id=draft_id,
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            **fields,
        )
        record_workspace_activity(
            self.db,
            workspace_id=workspace_id,
            activity_type="email_draft_saved",
            description=f"Saved email draft '{fields['subject']}'",
        )
        log_security_event(
            "email_history.draft_created",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=draft_id,
            ip=client_ip,
        )
        return serialize_history_detail_item(doc)

    def update_draft(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
        payload: DraftSaveRequest,
        client_ip: str | None = None,
    ) -> EmailHistoryDetailItem:
        existing = self.repo.find_by_id_in_workspace(workspace_id, email_id)
        if existing is None or str(existing.get("owner_user_id")) != owner_user_id:
            raise EmailSendingError(
                "Draft email not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="DRAFT_NOT_FOUND",
            )
        if existing.get("status") != str(EmailSendStatus.DRAFT):
            raise EmailSendingError(
                "Only draft emails can be edited.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="NOT_A_DRAFT",
            )

        fields = self._prepare_draft_fields(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            payload=payload,
        )
        updated = self.repo.update_draft(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            email_id=email_id,
            **fields,
        )
        if updated is None:
            raise EmailSendingError(
                "Draft email not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="DRAFT_NOT_FOUND",
            )
        log_security_event(
            "email_history.draft_updated",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=email_id,
            ip=client_ip,
        )
        return serialize_history_detail_item(updated)

    def delete_record(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
        client_ip: str | None = None,
    ) -> None:
        deleted = self.repo.soft_delete_owned(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            email_id=email_id,
        )
        if not deleted:
            raise EmailSendingError(
                "Email history record not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="EMAIL_RECORD_NOT_FOUND",
            )
        log_security_event(
            "email_history.deleted",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=email_id,
            ip=client_ip,
        )

    def check_delivery_status(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
    ) -> EmailHistoryDetailItem:
        """Refresh delivery tracking metadata honestly without fabricating delivery."""
        doc = self.repo.find_by_id_in_workspace(workspace_id, email_id)
        if doc is None or str(doc.get("owner_user_id")) != owner_user_id:
            raise EmailSendingError(
                "Email history record not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="EMAIL_RECORD_NOT_FOUND",
            )

        rec_status = EmailSendStatus(doc["status"])
        now = utc_now()

        if rec_status == EmailSendStatus.SENT:
            # Gmail/Outlook/SMTP send permissions confirm provider acceptance only;
            # never fabricate recipient inbox delivery without webhook/DSN confirmation.
            updated = self.repo.update_delivery_status(
                workspace_id=workspace_id,
                email_id=email_id,
                delivery_status=DeliveryStatus.ACCEPTED,
                checked_at=now,
            )
        elif rec_status == EmailSendStatus.FAILED:
            updated = self.repo.update_delivery_status(
                workspace_id=workspace_id,
                email_id=email_id,
                delivery_status=DeliveryStatus.FAILED,
                checked_at=now,
                failure_reason=doc.get("error_message"),
            )
        else:
            updated = doc

        return serialize_history_detail_item(updated or doc)
