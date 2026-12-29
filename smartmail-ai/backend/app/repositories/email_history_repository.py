"""Workspace-scoped MongoDB repository for Phase 7 & 8 email history and drafts."""

from datetime import datetime
import math
import re
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

from app.models.collections import EMAIL_HISTORY_COLLECTION
from app.models.enums import (
    DeliveryStatus,
    EmailBodyType,
    EmailProvider,
    EmailSendStatus,
)
from app.repositories.base import WorkspaceScopedRepository
from app.utils.datetime import utc_now

ALLOWED_HISTORY_SORT_FIELDS: dict[str, str] = {
    "created_at": "created_at",
    "sent_at": "sent_at",
    "updated_at": "updated_at",
    "subject": "subject",
    "status": "status",
}


class EmailHistoryRepository(WorkspaceScopedRepository):
    """Stores and queries outbound emails, drafts, and history scoped to `workspace_id`."""

    collection_name = EMAIL_HISTORY_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def create_record(
        self,
        *,
        email_id: str,
        workspace_id: str,
        owner_user_id: str,
        email_account_id: str,
        provider: EmailProvider,
        to: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        body_preview: str,
        attachment_ids: list[str],
        idempotency_key: str | None = None,
        sender_email: str | None = None,
        sender_display_name: str | None = None,
        body_type: EmailBodyType = EmailBodyType.TEXT,
        body_content: str = "",
        attachments: list[dict[str, Any]] | None = None,
        source: str = "compose",
        campaign_id: str | None = None,
        campaign_name: str | None = None,
        campaign_recipient_id: str | None = None,
        status: EmailSendStatus = EmailSendStatus.SENDING,
        scheduled_at: datetime | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        doc: dict[str, Any] = {
            "_id": email_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "email_account_id": email_account_id,
            "provider": str(provider),
            "sender_email": sender_email,
            "sender_display_name": sender_display_name,
            "source": source,
            "campaign_id": campaign_id,
            "campaign_name": campaign_name,
            "campaign_recipient_id": campaign_recipient_id,
            "to": list(to),
            "cc": list(cc),
            "bcc": list(bcc),
            "subject": subject,
            "body_type": str(body_type),
            "body_content": body_content,
            "body_preview": body_preview,
            "attachment_ids": list(attachment_ids),
            "attachments": list(attachments or []),
            "provider_message_id": None,
            "status": str(status),
            "delivery": {
                "status": str(DeliveryStatus.UNKNOWN),
                "last_checked_at": None,
                "delivered_at": None,
                "bounced_at": None,
                "failure_reason": None,
            },
            "error_code": None,
            "error_message": None,
            "scheduled_at": scheduled_at,
            "is_deleted": False,
            "deleted_at": None,
            "created_at": now,
            "updated_at": now,
            "sent_at": None,
        }
        if idempotency_key:
            doc["idempotency_key"] = idempotency_key
        self.collection.insert_one(doc)
        return doc

    def claim_due_scheduled_compose_email(self, *, worker_id: str) -> dict[str, Any] | None:
        """Atomically claim one scheduled 1-to-1 email whose scheduled_at has arrived."""
        now = utc_now()
        return self.collection.find_one_and_update(
            {
                "status": str(EmailSendStatus.QUEUED),
                "campaign_id": None,
                "is_deleted": {"$ne": True},
                "scheduled_at": {"$lte": now},
            },
            {
                "$set": {
                    "status": str(EmailSendStatus.SENDING),
                    "claimed_by_worker": worker_id,
                    "updated_at": now,
                }
            },
            sort=[("scheduled_at", ASCENDING)],
            return_document=True,
        )

    def cancel_scheduled_compose_email(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
    ) -> bool:
        now = utc_now()
        modified = self.update_one_in_workspace(
            workspace_id,
            {
                "_id": email_id,
                "owner_user_id": owner_user_id,
                "status": str(EmailSendStatus.QUEUED),
                "campaign_id": None,
                "is_deleted": {"$ne": True},
            },
            {
                "$set": {
                    "status": str(EmailSendStatus.FAILED),
                    "error_code": "SCHEDULE_CANCELLED",
                    "error_message": "Scheduled send was cancelled before dispatch.",
                    "updated_at": now,
                }
            },
        )
        return modified > 0

    def create_draft(
        self,
        *,
        email_id: str,
        workspace_id: str,
        owner_user_id: str,
        email_account_id: str | None,
        provider: EmailProvider | None,
        sender_email: str | None,
        sender_display_name: str | None,
        to: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        body_type: EmailBodyType,
        body_content: str,
        body_preview: str,
        attachment_ids: list[str],
        attachments: list[dict[str, Any]],
    ) -> dict[str, Any]:
        now = utc_now()
        doc: dict[str, Any] = {
            "_id": email_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "email_account_id": email_account_id,
            "provider": str(provider) if provider else None,
            "sender_email": sender_email,
            "sender_display_name": sender_display_name,
            "to": list(to),
            "cc": list(cc),
            "bcc": list(bcc),
            "subject": subject,
            "body_type": str(body_type),
            "body_content": body_content,
            "body_preview": body_preview,
            "attachment_ids": list(attachment_ids),
            "attachments": list(attachments),
            "provider_message_id": None,
            "status": str(EmailSendStatus.DRAFT),
            "delivery": {
                "status": str(DeliveryStatus.UNKNOWN),
                "last_checked_at": None,
                "delivered_at": None,
                "bounced_at": None,
                "failure_reason": None,
            },
            "error_code": None,
            "error_message": None,
            "idempotency_key": f"draft:{email_id}",
            "is_deleted": False,
            "deleted_at": None,
            "created_at": now,
            "updated_at": now,
            "sent_at": None,
        }
        self.collection.insert_one(doc)
        return doc

    def claim_due_scheduled_compose_email(self, *, worker_id: str) -> dict[str, Any] | None:
        """Atomically claim one scheduled 1-to-1 email whose scheduled_at has arrived."""
        now = utc_now()
        return self.collection.find_one_and_update(
            {
                "status": str(EmailSendStatus.QUEUED),
                "campaign_id": None,
                "is_deleted": {"$ne": True},
                "scheduled_at": {"$lte": now},
            },
            {
                "$set": {
                    "status": str(EmailSendStatus.SENDING),
                    "claimed_by_worker": worker_id,
                    "updated_at": now,
                }
            },
            sort=[("scheduled_at", ASCENDING)],
            return_document=True,
        )

    def cancel_scheduled_compose_email(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
    ) -> bool:
        now = utc_now()
        modified = self.update_one_in_workspace(
            workspace_id,
            {
                "_id": email_id,
                "owner_user_id": owner_user_id,
                "status": str(EmailSendStatus.QUEUED),
                "campaign_id": None,
                "is_deleted": {"$ne": True},
            },
            {
                "$set": {
                    "status": str(EmailSendStatus.FAILED),
                    "error_code": "SCHEDULE_CANCELLED",
                    "error_message": "Scheduled send was cancelled before dispatch.",
                    "updated_at": now,
                }
            },
        )
        return modified > 0

    def update_draft(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
        email_account_id: str | None,
        provider: EmailProvider | None,
        sender_email: str | None,
        sender_display_name: str | None,
        to: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        body_type: EmailBodyType,
        body_content: str,
        body_preview: str,
        attachment_ids: list[str],
        attachments: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        now = utc_now()
        modified = self.update_one_in_workspace(
            workspace_id,
            {
                "_id": email_id,
                "owner_user_id": owner_user_id,
                "status": str(EmailSendStatus.DRAFT),
                "is_deleted": {"$ne": True},
            },
            {
                "$set": {
                    "email_account_id": email_account_id,
                    "provider": str(provider) if provider else None,
                    "sender_email": sender_email,
                    "sender_display_name": sender_display_name,
                    "to": list(to),
                    "cc": list(cc),
                    "bcc": list(bcc),
                    "subject": subject,
                    "body_type": str(body_type),
                    "body_content": body_content,
                    "body_preview": body_preview,
                    "attachment_ids": list(attachment_ids),
                    "attachments": list(attachments),
                    "updated_at": now,
                }
            },
        )
        if modified == 0:
            existing = self.find_by_id_in_workspace(workspace_id, email_id)
            if existing is None or str(existing.get("owner_user_id")) != owner_user_id:
                return None
        return self.find_by_id_in_workspace(workspace_id, email_id)

    def promote_draft_to_sending(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
        email_account_id: str,
        provider: EmailProvider,
        sender_email: str | None,
        sender_display_name: str | None,
        to: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        body_type: EmailBodyType,
        body_content: str,
        body_preview: str,
        attachment_ids: list[str],
        attachments: list[dict[str, Any]],
        idempotency_key: str,
        target_status: EmailSendStatus = EmailSendStatus.SENDING,
        scheduled_at: datetime | None = None,
    ) -> bool:
        now = utc_now()
        modified = self.update_one_in_workspace(
            workspace_id,
            {
                "_id": email_id,
                "owner_user_id": owner_user_id,
                "status": str(EmailSendStatus.DRAFT),
                "is_deleted": {"$ne": True},
            },
            {
                "$set": {
                    "email_account_id": email_account_id,
                    "provider": str(provider),
                    "sender_email": sender_email,
                    "sender_display_name": sender_display_name,
                    "to": list(to),
                    "cc": list(cc),
                    "bcc": list(bcc),
                    "subject": subject,
                    "body_type": str(body_type),
                    "body_content": body_content,
                    "body_preview": body_preview,
                    "attachment_ids": list(attachment_ids),
                    "attachments": list(attachments),
                    "status": str(target_status),
                    "scheduled_at": scheduled_at,
                    "idempotency_key": idempotency_key,
                    "error_code": None,
                    "error_message": None,
                    "updated_at": now,
                }
            },
        )
        return modified > 0

    def mark_sent(
        self,
        *,
        workspace_id: str,
        email_id: str,
        provider_message_id: str | None,
        sent_at: datetime,
    ) -> dict[str, Any] | None:
        self.update_one_in_workspace(
            workspace_id,
            {"_id": email_id},
            {
                "$set": {
                    "status": str(EmailSendStatus.SENT),
                    "provider_message_id": provider_message_id,
                    "error_code": None,
                    "error_message": None,
                    "sent_at": sent_at,
                    "updated_at": sent_at,
                    "delivery.status": str(DeliveryStatus.ACCEPTED),
                    "delivery.last_checked_at": sent_at,
                }
            },
        )
        return self.find_by_id_in_workspace(workspace_id, email_id)

    def mark_failed(
        self,
        *,
        workspace_id: str,
        email_id: str,
        error_code: str,
        error_message: str,
    ) -> dict[str, Any] | None:
        now = utc_now()
        self.update_one_in_workspace(
            workspace_id,
            {"_id": email_id},
            {
                "$set": {
                    "status": str(EmailSendStatus.FAILED),
                    "error_code": error_code,
                    "error_message": error_message[:300],
                    "idempotency_key": f"failed:{email_id}",
                    "updated_at": now,
                    "delivery.status": str(DeliveryStatus.FAILED),
                    "delivery.last_checked_at": now,
                    "delivery.failure_reason": error_message[:300],
                },
            },
        )
        return self.find_by_id_in_workspace(workspace_id, email_id)

    def update_delivery_status(
        self,
        *,
        workspace_id: str,
        email_id: str,
        delivery_status: DeliveryStatus,
        checked_at: datetime,
        delivered_at: datetime | None = None,
        bounced_at: datetime | None = None,
        failure_reason: str | None = None,
    ) -> dict[str, Any] | None:
        updates: dict[str, Any] = {
            "delivery.status": str(delivery_status),
            "delivery.last_checked_at": checked_at,
            "updated_at": checked_at,
        }
        if delivered_at is not None:
            updates["delivery.delivered_at"] = delivered_at
        if bounced_at is not None:
            updates["delivery.bounced_at"] = bounced_at
        if failure_reason is not None:
            updates["delivery.failure_reason"] = failure_reason[:300]

        self.update_one_in_workspace(
            workspace_id,
            {"_id": email_id},
            {"$set": updates},
        )
        return self.find_by_id_in_workspace(workspace_id, email_id)

    def find_by_id_in_workspace(
        self,
        workspace_id: str,
        email_id: str,
        *,
        include_deleted: bool = False,
    ) -> dict[str, Any] | None:
        extra: dict[str, Any] = {"_id": email_id}
        if not include_deleted:
            extra["is_deleted"] = {"$ne": True}
        return self.find_one_in_workspace(workspace_id, extra)

    def find_by_idempotency_key(
        self,
        workspace_id: str,
        idempotency_key: str,
    ) -> dict[str, Any] | None:
        return self.find_one_in_workspace(
            workspace_id,
            {"idempotency_key": idempotency_key, "is_deleted": {"$ne": True}},
        )

    def list_history(
        self,
        workspace_id: str,
        *,
        owner_user_id: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        cursor = (
            self.collection.find(
                self._scope_filter(
                    workspace_id,
                    {"owner_user_id": owner_user_id, "is_deleted": {"$ne": True}},
                )
            )
            .sort("created_at", DESCENDING)
            .limit(max(1, min(limit, 100)))
        )
        return list(cursor)

    def list_paginated_history(
        self,
        workspace_id: str,
        *,
        owner_user_id: str,
        page: int = 1,
        limit: int = 10,
        search: str | None = None,
        status_filter: str | None = None,
        provider_filter: str | None = None,
        source_filter: str | None = None,
        campaign_id: str | None = None,
        email_account_id: str | None = None,
        has_attachments: bool | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[dict[str, Any]], int, int]:
        extra: dict[str, Any] = {
            "owner_user_id": owner_user_id,
            "is_deleted": {"$ne": True},
        }

        if status_filter and status_filter.strip().lower() != "all":
            extra["status"] = status_filter.strip().lower()

        if provider_filter and provider_filter.strip().lower() != "all":
            extra["provider"] = provider_filter.strip().lower()

        if email_account_id and email_account_id.strip():
            extra["email_account_id"] = email_account_id.strip()

        if campaign_id and campaign_id.strip():
            extra["campaign_id"] = campaign_id.strip()

        and_clauses: list[dict[str, Any]] = []
        if source_filter and source_filter.strip().lower() != "all":
            normalized_source = source_filter.strip().lower()
            if normalized_source == "campaign":
                and_clauses.append(
                    {
                        "$or": [
                            {"source": "campaign"},
                            {"campaign_id": {"$ne": None}},
                        ]
                    }
                )
            elif normalized_source == "compose":
                and_clauses.append(
                    {
                        "$or": [
                            {"source": "compose"},
                            {"source": {"$exists": False}, "campaign_id": None},
                        ]
                    }
                )

        if has_attachments is True:
            extra["attachment_ids.0"] = {"$exists": True}
        elif has_attachments is False:
            extra["attachment_ids.0"] = {"$exists": False}

        if date_from is not None or date_to is not None:
            range_filter: dict[str, Any] = {}
            if date_from is not None:
                range_filter["$gte"] = date_from
            if date_to is not None:
                range_filter["$lte"] = date_to
            extra["created_at"] = range_filter

        if search and search.strip():
            escaped = re.escape(search.strip())
            regex = {"$regex": escaped, "$options": "i"}
            and_clauses.append(
                {
                    "$or": [
                        {"subject": regex},
                        {"body_preview": regex},
                        {"sender_email": regex},
                        {"campaign_name": regex},
                        {"to": regex},
                        {"cc": regex},
                    ]
                }
            )

        if and_clauses:
            extra["$and"] = and_clauses

        scoped = self._scope_filter(workspace_id, extra)
        total = self.collection.count_documents(scoped)
        total_pages = max(1, math.ceil(total / limit)) if limit > 0 else 1

        sort_field = ALLOWED_HISTORY_SORT_FIELDS.get(sort_by, "created_at")
        direction = ASCENDING if sort_order.lower() == "asc" else DESCENDING
        skip = (page - 1) * limit

        cursor = (
            self.collection.find(scoped)
            .sort([(sort_field, direction), ("_id", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )
        return list(cursor), total, total_pages

    def get_summary_counts(
        self,
        workspace_id: str,
        *,
        owner_user_id: str,
    ) -> dict[str, int]:
        base = {"owner_user_id": owner_user_id, "is_deleted": {"$ne": True}}
        return {
            "total": self.count_in_workspace(workspace_id, base),
            "sent": self.count_in_workspace(
                workspace_id, {**base, "status": str(EmailSendStatus.SENT)}
            ),
            "draft": self.count_in_workspace(
                workspace_id, {**base, "status": str(EmailSendStatus.DRAFT)}
            ),
            "failed": self.count_in_workspace(
                workspace_id, {**base, "status": str(EmailSendStatus.FAILED)}
            ),
            "sending": self.count_in_workspace(
                workspace_id, {**base, "status": str(EmailSendStatus.SENDING)}
            ),
        }

    def soft_delete_owned(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
    ) -> bool:
        now = utc_now()
        modified = self.update_one_in_workspace(
            workspace_id,
            {
                "_id": email_id,
                "owner_user_id": owner_user_id,
                "is_deleted": {"$ne": True},
            },
            {
                "$set": {
                    "is_deleted": True,
                    "deleted_at": now,
                    "updated_at": now,
                    "idempotency_key": f"deleted:{email_id}",
                }
            },
        )
        return modified > 0

    def upsert_campaign_history_record(
        self,
        *,
        email_id: str,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        campaign_name: str,
        campaign_recipient_id: str,
        email_account_id: str,
        provider: EmailProvider,
        sender_email: str | None,
        sender_display_name: str | None,
        to_email: str,
        subject: str,
        body_type: EmailBodyType,
        body_content: str,
        body_preview: str,
        attachment_ids: list[str],
        attachments: list[dict[str, Any]],
        status: EmailSendStatus,
        provider_message_id: str | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        sent_at: datetime | None = None,
    ) -> dict[str, Any]:
        """Insert or update campaign recipient history without duplicating rows on retry."""
        now = utc_now()
        idempotency_key = f"campaign:{campaign_id}:{campaign_recipient_id}"
        existing = self.find_one_in_workspace(
            workspace_id,
            {"idempotency_key": idempotency_key, "is_deleted": {"$ne": True}},
        )
        delivery_status = (
            str(DeliveryStatus.ACCEPTED)
            if status == EmailSendStatus.SENT
            else str(DeliveryStatus.FAILED)
        )
        if existing is not None:
            self.update_one_in_workspace(
                workspace_id,
                {"_id": existing["_id"]},
                {
                    "$set": {
                        "email_account_id": email_account_id,
                        "provider": str(provider),
                        "sender_email": sender_email,
                        "sender_display_name": sender_display_name,
                        "subject": subject,
                        "body_type": str(body_type),
                        "body_content": body_content,
                        "body_preview": body_preview,
                        "status": str(status),
                        "provider_message_id": provider_message_id,
                        "error_code": error_code,
                        "error_message": error_message[:300] if error_message else None,
                        "sent_at": sent_at,
                        "updated_at": now,
                        "delivery": {
                            "status": delivery_status,
                            "last_checked_at": now,
                            "delivered_at": None,
                            "bounced_at": None,
                            "failure_reason": error_message[:300] if error_message else None,
                        },
                    }
                },
            )
            return self.find_by_id_in_workspace(workspace_id, str(existing["_id"])) or existing

        doc: dict[str, Any] = {
            "_id": email_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "email_account_id": email_account_id,
            "provider": str(provider),
            "sender_email": sender_email,
            "sender_display_name": sender_display_name,
            "source": "campaign",
            "campaign_id": campaign_id,
            "campaign_name": campaign_name,
            "campaign_recipient_id": campaign_recipient_id,
            "to": [to_email],
            "cc": [],
            "bcc": [],
            "subject": subject,
            "body_type": str(body_type),
            "body_content": body_content,
            "body_preview": body_preview,
            "attachment_ids": list(attachment_ids),
            "attachments": list(attachments),
            "provider_message_id": provider_message_id,
            "status": str(status),
            "delivery": {
                "status": delivery_status,
                "last_checked_at": now,
                "delivered_at": None,
                "bounced_at": None,
                "failure_reason": error_message[:300] if error_message else None,
            },
            "error_code": error_code,
            "error_message": error_message[:300] if error_message else None,
            "idempotency_key": idempotency_key,
            "is_deleted": False,
            "deleted_at": None,
            "created_at": now,
            "updated_at": now,
            "sent_at": sent_at,
        }
        self.collection.insert_one(doc)
        return doc

    def claim_due_scheduled_compose_email(self, *, worker_id: str) -> dict[str, Any] | None:
        """Atomically claim one scheduled 1-to-1 email whose scheduled_at has arrived."""
        now = utc_now()
        return self.collection.find_one_and_update(
            {
                "status": str(EmailSendStatus.QUEUED),
                "campaign_id": None,
                "is_deleted": {"$ne": True},
                "scheduled_at": {"$lte": now},
            },
            {
                "$set": {
                    "status": str(EmailSendStatus.SENDING),
                    "claimed_by_worker": worker_id,
                    "updated_at": now,
                }
            },
            sort=[("scheduled_at", ASCENDING)],
            return_document=True,
        )

    def cancel_scheduled_compose_email(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_id: str,
    ) -> bool:
        now = utc_now()
        modified = self.update_one_in_workspace(
            workspace_id,
            {
                "_id": email_id,
                "owner_user_id": owner_user_id,
                "status": str(EmailSendStatus.QUEUED),
                "campaign_id": None,
                "is_deleted": {"$ne": True},
            },
            {
                "$set": {
                    "status": str(EmailSendStatus.FAILED),
                    "error_code": "SCHEDULE_CANCELLED",
                    "error_message": "Scheduled send was cancelled before dispatch.",
                    "updated_at": now,
                }
            },
        )
        return modified > 0
