"""Workspace-scoped MongoDB repositories for campaigns, recipients, jobs, and import batches."""

from datetime import datetime
import math
import re
from typing import Any
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import BulkWriteError

from app.models.collections import (
    CAMPAIGN_DELIVERIES_COLLECTION,
    CAMPAIGN_IMPORTS_COLLECTION,
    CAMPAIGN_JOBS_COLLECTION,
    CAMPAIGN_RECIPIENTS_COLLECTION,
    EMAIL_CAMPAIGNS_COLLECTION,
)
from app.models.enums import (
    CampaignJobStatus,
    CampaignRecipientStatus,
    CampaignRecipientValidationStatus,
    CampaignStatus,
)
from app.repositories.base import WorkspaceScopedRepository
from app.utils.datetime import utc_now

ALLOWED_CAMPAIGN_SORT_FIELDS = {
    "created_at": "created_at",
    "updated_at": "updated_at",
    "campaign_name": "campaign_name",
    "status": "status",
    "total_recipients": "total_recipients",
}

ALLOWED_RECIPIENT_SORT_FIELDS = {
    "row_number": "row_number",
    "normalized_email": "normalized_email",
    "name": "name",
    "company": "company",
    "validation_status": "validation_status",
    "status": "status",
}


class CampaignImportRepository(WorkspaceScopedRepository):
    """Stores parsed spreadsheet imports scoped to workspace with 24h TTL expiry."""

    collection_name = CAMPAIGN_IMPORTS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def save_import_batch(self, doc: dict[str, Any]) -> dict[str, Any]:
        self.collection.insert_one(doc)
        return doc

    def find_import(self, workspace_id: str, owner_user_id: str, import_id: str) -> dict[str, Any] | None:
        return self.find_one_in_workspace(
            workspace_id,
            {"_id": import_id, "owner_user_id": owner_user_id},
        )

    def update_selected_sheets(
        self,
        workspace_id: str,
        import_id: str,
        selected_sheets: list[str],
    ) -> int:
        return self.update_one_in_workspace(
            workspace_id,
            {"_id": import_id},
            {"$set": {"selected_sheets": selected_sheets, "updated_at": utc_now()}},
        )


class CampaignRepository(WorkspaceScopedRepository):
    """Stores and queries bulk email campaigns scoped to `workspace_id`."""

    collection_name = EMAIL_CAMPAIGNS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def create_campaign(self, doc: dict[str, Any]) -> dict[str, Any]:
        self.collection.insert_one(doc)
        return doc

    def find_owned_campaign(
        self,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
    ) -> dict[str, Any] | None:
        return self.find_one_in_workspace(
            workspace_id,
            {"_id": campaign_id, "owner_user_id": owner_user_id, "is_deleted": {"$ne": True}},
        )

    def update_campaign_fields(
        self,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        updates["updated_at"] = utc_now()
        self.update_one_in_workspace(
            workspace_id,
            {"_id": campaign_id, "owner_user_id": owner_user_id, "is_deleted": {"$ne": True}},
            {"$set": updates},
        )
        return self.find_owned_campaign(workspace_id, owner_user_id, campaign_id)

    def soft_delete_draft(self, workspace_id: str, owner_user_id: str, campaign_id: str) -> bool:
        now = utc_now()
        return (
            self.update_one_in_workspace(
                workspace_id,
                {
                    "_id": campaign_id,
                    "owner_user_id": owner_user_id,
                    "status": {"$in": [str(CampaignStatus.DRAFT), str(CampaignStatus.VALIDATED)]},
                    "is_deleted": {"$ne": True},
                },
                {"$set": {"is_deleted": True, "deleted_at": now, "updated_at": now}},
            )
            > 0
        )

    def list_campaigns_paginated(
        self,
        workspace_id: str,
        *,
        owner_user_id: str,
        page: int = 1,
        limit: int = 10,
        search: str | None = None,
        status_filter: str = "all",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[dict[str, Any]], int, int]:
        query: dict[str, Any] = {
            "owner_user_id": owner_user_id,
            "is_deleted": {"$ne": True},
        }
        if status_filter and status_filter != "all":
            query["status"] = status_filter
        if search and search.strip():
            escaped = re.escape(search.strip())
            query["$or"] = [
                {"campaign_name": {"$regex": escaped, "$options": "i"}},
                {"subject_template": {"$regex": escaped, "$options": "i"}},
                {"sender_email": {"$regex": escaped, "$options": "i"}},
            ]
        if date_from or date_to:
            created_range: dict[str, Any] = {}
            if date_from:
                created_range["$gte"] = date_from
            if date_to:
                created_range["$lte"] = date_to
            query["created_at"] = created_range

        scoped = self._scope_filter(workspace_id, query)
        total = self.collection.count_documents(scoped)
        total_pages = max(1, math.ceil(total / limit)) if total else 1
        sort_field = ALLOWED_CAMPAIGN_SORT_FIELDS.get(sort_by, "created_at")
        direction = ASCENDING if sort_order == "asc" else DESCENDING
        skip = (max(1, page) - 1) * limit
        docs = list(
            self.collection.find(scoped)
            .sort([(sort_field, direction), ("_id", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )
        return docs, total, total_pages

    def get_dashboard_stats(self, workspace_id: str, owner_user_id: str) -> dict[str, int]:
        base = self._scope_filter(
            workspace_id,
            {"owner_user_id": owner_user_id, "is_deleted": {"$ne": True}},
        )
        docs = list(
            self.collection.find(
                base,
                {
                    "status": 1,
                    "selected_recipients": 1,
                    "total_recipients": 1,
                    "sent_count": 1,
                    "failed_count": 1,
                },
            )
        )
        stats = {
            "total_campaigns": len(docs),
            "draft_campaigns": 0,
            "active_campaigns": 0,
            "completed_campaigns": 0,
            "failed_campaigns": 0,
            "total_recipients": 0,
            "total_sent": 0,
            "total_failed": 0,
        }
        active_statuses = {
            str(CampaignStatus.SCHEDULED),
            str(CampaignStatus.QUEUED),
            str(CampaignStatus.SENDING),
            str(CampaignStatus.PAUSED),
        }
        completed_statuses = {
            str(CampaignStatus.COMPLETED),
            str(CampaignStatus.COMPLETED_WITH_ERRORS),
        }
        draft_statuses = {str(CampaignStatus.DRAFT), str(CampaignStatus.VALIDATED)}
        for doc in docs:
            st = str(doc.get("status") or "")
            if st in draft_statuses:
                stats["draft_campaigns"] += 1
            elif st in active_statuses:
                stats["active_campaigns"] += 1
            elif st in completed_statuses:
                stats["completed_campaigns"] += 1
            elif st in {str(CampaignStatus.FAILED), str(CampaignStatus.CANCELLED)}:
                stats["failed_campaigns"] += 1
            stats["total_recipients"] += int(doc.get("total_recipients") or 0)
            stats["total_sent"] += int(doc.get("sent_count") or 0)
            stats["total_failed"] += int(doc.get("failed_count") or 0)
        return stats


class CampaignRecipientRepository(WorkspaceScopedRepository):
    """Stores paginated per-recipient validation and delivery tracking rows."""

    collection_name = CAMPAIGN_RECIPIENTS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def delete_for_campaign(self, workspace_id: str, campaign_id: str) -> int:
        res = self.collection.delete_many(
            self._scope_filter(workspace_id, {"campaign_id": campaign_id})
        )
        return res.deleted_count

    def insert_many_recipients(self, docs: list[dict[str, Any]]) -> None:
        if not docs:
            return
        # Chunk writes cleanly to support thousands of rows without oversized single BSON batches.
        chunk_size = 500
        for idx in range(0, len(docs), chunk_size):
            self.collection.insert_many(docs[idx : idx + chunk_size])

    def insert_one_recipient(self, doc: dict[str, Any]) -> dict[str, Any]:
        self.collection.insert_one(doc)
        return doc

    def list_recipients_paginated(
        self,
        workspace_id: str,
        *,
        campaign_id: str,
        page: int = 1,
        limit: int = 20,
        search: str | None = None,
        validation_filter: str = "all",
        status_filter: str = "all",
        sort_by: str = "row_number",
        sort_order: str = "asc",
    ) -> tuple[list[dict[str, Any]], int, int]:
        query: dict[str, Any] = {"campaign_id": campaign_id}
        if validation_filter and validation_filter != "all":
            query["validation_status"] = validation_filter
        if status_filter and status_filter != "all":
            query["status"] = status_filter
        if search and search.strip():
            escaped = re.escape(search.strip())
            query["$or"] = [
                {"normalized_email": {"$regex": escaped, "$options": "i"}},
                {"name": {"$regex": escaped, "$options": "i"}},
                {"company": {"$regex": escaped, "$options": "i"}},
                {"designation": {"$regex": escaped, "$options": "i"}},
            ]

        scoped = self._scope_filter(workspace_id, query)
        total = self.collection.count_documents(scoped)
        total_pages = max(1, math.ceil(total / limit)) if total else 1
        sort_field = ALLOWED_RECIPIENT_SORT_FIELDS.get(sort_by, "row_number")
        direction = ASCENDING if sort_order == "asc" else DESCENDING
        skip = (max(1, page) - 1) * limit
        docs = list(
            self.collection.find(scoped)
            .sort([(sort_field, direction), ("_id", ASCENDING)])
            .skip(skip)
            .limit(limit)
        )
        return docs, total, total_pages

    def find_valid_selected_by_index(
        self,
        workspace_id: str,
        campaign_id: str,
        index: int,
    ) -> tuple[dict[str, Any] | None, int]:
        scoped = self._scope_filter(
            workspace_id,
            {
                "campaign_id": campaign_id,
                "validation_status": str(CampaignRecipientValidationStatus.VALID),
                "selected": True,
            },
        )
        total = self.collection.count_documents(scoped)
        if total == 0:
            return None, 0
        clamped = max(0, min(index, total - 1))
        docs = list(
            self.collection.find(scoped)
            .sort([("row_number", ASCENDING), ("_id", ASCENDING)])
            .skip(clamped)
            .limit(1)
        )
        return (docs[0] if docs else None), total

    def bulk_update_selection(
        self,
        workspace_id: str,
        campaign_id: str,
        recipient_ids: list[str],
        selected: bool,
    ) -> int:
        res = self.collection.update_many(
            self._scope_filter(
                workspace_id,
                {
                    "campaign_id": campaign_id,
                    "_id": {"$in": recipient_ids},
                    "validation_status": str(CampaignRecipientValidationStatus.VALID),
                },
            ),
            {"$set": {"selected": selected, "updated_at": utc_now()}},
        )
        return res.modified_count

    def delete_recipients(
        self,
        workspace_id: str,
        campaign_id: str,
        recipient_ids: list[str],
    ) -> int:
        res = self.collection.delete_many(
            self._scope_filter(
                workspace_id,
                {"campaign_id": campaign_id, "_id": {"$in": recipient_ids}},
            )
        )
        return res.deleted_count

    def get_counts(self, workspace_id: str, campaign_id: str) -> dict[str, int]:
        scoped = self._scope_filter(workspace_id, {"campaign_id": campaign_id})
        docs = list(
            self.collection.find(
                scoped,
                {"validation_status": 1, "selected": 1, "status": 1, "error_category": 1},
            )
        )
        counts = {
            "total_recipients": len(docs),
            "valid_recipients": 0,
            "invalid_recipients": 0,
            "duplicate_recipients": 0,
            "missing_email_count": 0,
            "suppressed_count": 0,
            "selected_recipients": 0,
            "sent_count": 0,
            "failed_count": 0,
            "pending_count": 0,
            "bounced_count": 0,
            "skipped_count": 0,
        }
        for doc in docs:
            val = str(doc.get("validation_status") or "")
            st = str(doc.get("status") or "")
            is_sel = bool(doc.get("selected"))
            if val == CampaignRecipientValidationStatus.VALID:
                counts["valid_recipients"] += 1
                if is_sel:
                    counts["selected_recipients"] += 1
            elif val == CampaignRecipientValidationStatus.INVALID:
                counts["invalid_recipients"] += 1
            elif val == CampaignRecipientValidationStatus.DUPLICATE:
                counts["duplicate_recipients"] += 1
            elif val == CampaignRecipientValidationStatus.MISSING_EMAIL:
                counts["missing_email_count"] += 1
            elif val == CampaignRecipientValidationStatus.SUPPRESSED:
                counts["suppressed_count"] += 1

            if st == CampaignRecipientStatus.SENT:
                counts["sent_count"] += 1
            elif st == CampaignRecipientStatus.FAILED:
                counts["failed_count"] += 1
            elif st == CampaignRecipientStatus.BOUNCED:
                counts["bounced_count"] += 1
            elif st in {
                CampaignRecipientStatus.SKIPPED,
                CampaignRecipientStatus.SUPPRESSED,
            }:
                counts["skipped_count"] += 1
            elif is_sel and st in {
                CampaignRecipientStatus.PENDING,
                CampaignRecipientStatus.QUEUED,
                CampaignRecipientStatus.PROCESSING,
                CampaignRecipientStatus.SENDING,
            }:
                counts["pending_count"] += 1
        return counts

    def claim_next_due_recipient(
        self,
        workspace_id: str,
        campaign_id: str,
        *,
        worker_id: str,
    ) -> dict[str, Any] | None:
        now = utc_now()
        return self.collection.find_one_and_update(
            self._scope_filter(
                workspace_id,
                {
                    "campaign_id": campaign_id,
                    "validation_status": str(CampaignRecipientValidationStatus.VALID),
                    "selected": True,
                    "status": {
                        "$in": [
                            str(CampaignRecipientStatus.PENDING),
                            str(CampaignRecipientStatus.QUEUED),
                        ]
                    },
                    "$or": [
                        {"next_retry_at": None},
                        {"next_retry_at": {"$exists": False}},
                        {"next_retry_at": {"$lte": now}},
                    ],
                },
            ),
            {
                "$set": {
                    "status": str(CampaignRecipientStatus.PROCESSING),
                    "claimed_by_worker": worker_id,
                    "claimed_at": now,
                    "updated_at": now,
                }
            },
            sort=[("row_number", ASCENDING), ("_id", ASCENDING)],
            return_document=True,
        )

    def requeue_selected_recipients(self, workspace_id: str, campaign_id: str) -> int:
        now = utc_now()
        res = self.collection.update_many(
            self._scope_filter(
                workspace_id,
                {
                    "campaign_id": campaign_id,
                    "validation_status": str(CampaignRecipientValidationStatus.VALID),
                    "selected": True,
                    "status": str(CampaignRecipientStatus.PENDING),
                },
            ),
            {"$set": {"status": str(CampaignRecipientStatus.QUEUED), "updated_at": now}},
        )
        # Skip non-selected or invalid/duplicate/suppressed recipients cleanly
        self.collection.update_many(
            self._scope_filter(
                workspace_id,
                {
                    "campaign_id": campaign_id,
                    "status": str(CampaignRecipientStatus.PENDING),
                    "$or": [
                        {"selected": False},
                        {"validation_status": {"$ne": str(CampaignRecipientValidationStatus.VALID)}},
                    ],
                },
            ),
            {"$set": {"status": str(CampaignRecipientStatus.SKIPPED), "updated_at": now}},
        )
        return res.modified_count

    def reset_stale_processing(self, workspace_id: str, campaign_id: str) -> int:
        now = utc_now()
        res = self.collection.update_many(
            self._scope_filter(
                workspace_id,
                {
                    "campaign_id": campaign_id,
                    "status": str(CampaignRecipientStatus.PROCESSING),
                },
            ),
            {
                "$set": {
                    "status": str(CampaignRecipientStatus.QUEUED),
                    "claimed_by_worker": None,
                    "updated_at": now,
                }
            },
        )
        return res.modified_count


class CampaignJobRepository(WorkspaceScopedRepository):
    """Durable MongoDB queue and lease state for bulk email campaign execution."""

    collection_name = CAMPAIGN_JOBS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def upsert_job(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        status: CampaignJobStatus,
        total_count: int,
        batch_size: int,
        rate_per_minute: int,
        scheduled_at: datetime | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        existing = self.find_one_in_workspace(workspace_id, {"campaign_id": campaign_id})
        if existing is not None:
            self.update_one_in_workspace(
                workspace_id,
                {"_id": existing["_id"]},
                {
                    "$set": {
                        "status": str(status),
                        "total_count": total_count,
                        "batch_size": batch_size,
                        "rate_per_minute": rate_per_minute,
                        "scheduled_at": scheduled_at,
                        "lease_expires_at": None,
                        "worker_id": None,
                        "last_error": None,
                        "updated_at": now,
                    }
                },
            )
            return self.find_one_in_workspace(workspace_id, {"_id": existing["_id"]}) or existing

        doc = {
            "_id": str(uuid4()),
            "campaign_id": campaign_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "status": str(status),
            "processed_count": 0,
            "total_count": total_count,
            "batch_size": batch_size,
            "rate_per_minute": rate_per_minute,
            "scheduled_at": scheduled_at,
            "worker_id": None,
            "lease_expires_at": None,
            "last_error": None,
            "last_processed_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.collection.insert_one(doc)
        return doc

    def find_by_campaign(self, workspace_id: str, campaign_id: str) -> dict[str, Any] | None:
        return self.find_one_in_workspace(workspace_id, {"campaign_id": campaign_id})

    def claim_next_due_job(self, *, worker_id: str, lease_expires_at: datetime) -> dict[str, Any] | None:
        now = utc_now()
        return self.collection.find_one_and_update(
            {
                "status": {"$in": [str(CampaignJobStatus.QUEUED), str(CampaignJobStatus.RUNNING)]},
                "$and": [
                    {
                        "$or": [
                            {"scheduled_at": None},
                            {"scheduled_at": {"$exists": False}},
                            {"scheduled_at": {"$lte": now}},
                        ]
                    },
                    {
                        "$or": [
                            {"lease_expires_at": None},
                            {"lease_expires_at": {"$exists": False}},
                            {"lease_expires_at": {"$lte": now}},
                        ]
                    },
                ],
            },
            {
                "$set": {
                    "status": str(CampaignJobStatus.RUNNING),
                    "worker_id": worker_id,
                    "lease_expires_at": lease_expires_at,
                    "updated_at": now,
                }
            },
            sort=[("created_at", ASCENDING)],
            return_document=True,
        )

    def release_or_update_job(
        self,
        workspace_id: str,
        job_id: str,
        *,
        status: CampaignJobStatus,
        processed_count: int,
        last_error: str | None = None,
    ) -> int:
        now = utc_now()
        return self.update_one_in_workspace(
            workspace_id,
            {"_id": job_id},
            {
                "$set": {
                    "status": str(status),
                    "processed_count": processed_count,
                    "last_error": last_error,
                    "last_processed_at": now,
                    "worker_id": None,
                    "lease_expires_at": None,
                    "updated_at": now,
                }
            },
        )


class CampaignDeliveryRepository(WorkspaceScopedRepository):
    """Stores idempotent per-recipient delivery jobs keyed uniquely by `(campaign_id, recipient_id)`."""

    collection_name = CAMPAIGN_DELIVERIES_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def ensure_delivery_jobs_for_recipients(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        sender_account_id: str | None,
        provider: str | None,
        recipients: list[dict[str, Any]],
        initial_status: CampaignRecipientStatus = CampaignRecipientStatus.QUEUED,
    ) -> int:
        """Create one delivery job per recipient idempotently without duplicating existing jobs."""
        if not recipients:
            return 0
        now = utc_now()
        existing_ids = {
            str(doc["_id"])
            for doc in self.collection.find(
                self._scope_filter(workspace_id, {"campaign_id": campaign_id}),
                {"_id": 1},
            )
        }
        to_insert: list[dict[str, Any]] = []
        for rec in recipients:
            rec_id = str(rec["_id"])
            delivery_id = f"{campaign_id}:{rec_id}"
            if delivery_id in existing_ids:
                continue
            to_insert.append(
                {
                    "_id": delivery_id,
                    "campaign_id": campaign_id,
                    "recipient_id": rec_id,
                    "workspace_id": workspace_id,
                    "owner_user_id": owner_user_id,
                    "recipient_email": str(rec.get("normalized_email") or ""),
                    "sender_account_id": sender_account_id,
                    "personalized_subject": rec.get("personalized_subject") or "",
                    "status": str(initial_status),
                    "attempt_count": int(rec.get("attempt_count") or 0),
                    "provider": provider,
                    "provider_message_id": rec.get("provider_message_id"),
                    "sent_at": rec.get("sent_at"),
                    "last_attempt_at": rec.get("last_attempt_at"),
                    "error_category": rec.get("error_category"),
                    "error_message": rec.get("error_message"),
                    "created_at": now,
                    "updated_at": now,
                }
            )
        chunk_size = 500
        inserted = 0
        for idx in range(0, len(to_insert), chunk_size):
            chunk = to_insert[idx : idx + chunk_size]
            try:
                res = self.collection.insert_many(chunk, ordered=False)
                inserted += len(res.inserted_ids)
            except BulkWriteError as exc:
                write_errors = (exc.details or {}).get("writeErrors") or []
                non_dup = [err for err in write_errors if err.get("code") != 11000]
                if non_dup:
                    raise
                inserted += int((exc.details or {}).get("nInserted") or 0)
        return inserted

    def sync_delivery_state(
        self,
        *,
        workspace_id: str,
        campaign_id: str,
        recipient_id: str,
        fields: dict[str, Any],
    ) -> None:
        """Upsert/sync the delivery record for `(campaign_id, recipient_id)` atomically."""
        now = utc_now()
        updates = {**fields, "updated_at": now}
        self.collection.update_one(
            {
                "workspace_id": workspace_id,
                "campaign_id": campaign_id,
                "recipient_id": recipient_id,
            },
            {
                "$set": updates,
                "$setOnInsert": {
                    "_id": f"{campaign_id}:{recipient_id}",
                    "campaign_id": campaign_id,
                    "recipient_id": recipient_id,
                    "workspace_id": workspace_id,
                    "created_at": now,
                },
            },
            upsert=True,
        )

    def cancel_pending_deliveries(self, workspace_id: str, campaign_id: str) -> int:
        now = utc_now()
        res = self.collection.update_many(
            self._scope_filter(
                workspace_id,
                {
                    "campaign_id": campaign_id,
                    "status": {
                        "$in": [
                            str(CampaignRecipientStatus.PENDING),
                            str(CampaignRecipientStatus.QUEUED),
                        ]
                    },
                },
            ),
            {"$set": {"status": str(CampaignRecipientStatus.SKIPPED), "updated_at": now}},
        )
        return res.modified_count

    def requeue_failed_deliveries(
        self,
        workspace_id: str,
        campaign_id: str,
        *,
        recipient_ids: list[str] | None = None,
    ) -> int:
        now = utc_now()
        query: dict[str, Any] = {
            "campaign_id": campaign_id,
            "status": str(CampaignRecipientStatus.FAILED),
        }
        if recipient_ids is not None:
            query["recipient_id"] = {"$in": recipient_ids}
        res = self.collection.update_many(
            self._scope_filter(workspace_id, query),
            {
                "$set": {
                    "status": str(CampaignRecipientStatus.QUEUED),
                    "error_message": None,
                    "updated_at": now,
                }
            },
        )
        return res.modified_count
