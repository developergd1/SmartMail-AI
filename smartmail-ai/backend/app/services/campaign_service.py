"""Core orchestration service for Bulk Email Campaigns, imports, previews, controls, analytics, and suppressions."""

import csv
from datetime import datetime, timedelta
import io
from typing import Any
from uuid import uuid4

from fastapi import status
from pymongo.database import Database

from app.core.audit import log_security_event
from app.core.database import require_database
from app.models.enums import (
    CampaignErrorCategory,
    CampaignJobStatus,
    CampaignRecipientStatus,
    CampaignRecipientValidationStatus,
    CampaignSendingMode,
    CampaignStatus,
    CampaignType,
    DeliveryStatus,
    EmailAccountStatus,
    EmailBodyType,
    EmailProvider,
    SuppressionReason,
)
from app.repositories.campaign_repository import (
    CampaignDeliveryRepository,
    CampaignImportRepository,
    CampaignJobRepository,
    CampaignRecipientRepository,
    CampaignRepository,
)
from app.repositories.document_repository import DocumentRepository
from app.repositories.email_account_repository import (
    EmailAccountRepository,
    record_workspace_activity,
)
from app.repositories.suppression_repository import SuppressionRepository
from app.schemas.campaign import (
    BulkRecipientActionRequest,
    CampaignAnalyticsData,
    CampaignCreateRequest,
    CampaignDashboardStats,
    CampaignError,
    CampaignImportApplyData,
    CampaignImportRecipientsRequest,
    CampaignItem,
    CampaignJobSummary,
    CampaignListData,
    CampaignPreviewData,
    CampaignPreviewItem,
    CampaignRecipientItem,
    CampaignRecipientPage,
    CampaignSendConfirmRequest,
    CampaignUpdateRequest,
    CampaignValidationSummary,
    CampaignValidationWarning,
    DetectedColumnMapping,
    ManualRecipientRequest,
    SpreadsheetImportData,
    SuppressionCreateRequest,
    SuppressionEntryItem,
)
from app.services.email_validation_service import sanitize_html_content
from app.services.personalization_service import (
    build_unsubscribe_url,
    create_unsubscribe_token,
    extract_template_placeholders,
    find_unresolved_placeholders,
    render_template_for_recipient,
    verify_unsubscribe_token,
)
from app.services.recipient_validation_service import (
    RecipientValidationService,
    validate_recipient_email_syntax,
)
from app.services.spreadsheet_parser_service import (
    SpreadsheetParserService,
    sanitize_csv_cell,
)
from app.utils.datetime import ensure_utc, utc_now

_PERMANENT_NON_RETRYABLE_ERRORS = {
    str(CampaignErrorCategory.INVALID_RECIPIENT),
}


def serialize_campaign(doc: dict[str, Any]) -> CampaignItem:
    return CampaignItem(
        id=str(doc["_id"]),
        workspace_id=str(doc["workspace_id"]),
        owner_user_id=str(doc["owner_user_id"]),
        campaign_name=str(doc["campaign_name"]),
        sender_account_id=doc.get("sender_account_id"),
        sender_email=doc.get("sender_email"),
        sender_provider=EmailProvider(doc["sender_provider"]) if doc.get("sender_provider") else None,
        subject_template=str(doc.get("subject_template") or ""),
        body_template=str(doc.get("body_template") or ""),
        body_format=EmailBodyType(doc.get("body_format") or EmailBodyType.HTML),
        attachment_ids=list(doc.get("attachment_ids") or []),
        campaign_type=CampaignType(doc.get("campaign_type") or CampaignType.MARKETING),
        sending_mode=CampaignSendingMode(doc.get("sending_mode") or CampaignSendingMode.INDIVIDUAL),
        unsubscribe_enabled=bool(doc.get("unsubscribe_enabled", True)),
        permission_confirmed=bool(doc.get("permission_confirmed", False)),
        batch_size=int(doc.get("batch_size") or 20),
        rate_per_minute=int(doc.get("rate_per_minute") or 30),
        status=CampaignStatus(doc["status"]),
        available_placeholders=list(doc.get("available_placeholders") or []),
        total_recipients=int(doc.get("total_recipients") or 0),
        valid_recipients=int(doc.get("valid_recipients") or 0),
        invalid_recipients=int(doc.get("invalid_recipients") or 0),
        duplicate_recipients=int(doc.get("duplicate_recipients") or 0),
        missing_email_count=int(doc.get("missing_email_count") or 0),
        suppressed_count=int(doc.get("suppressed_count") or 0),
        selected_recipients=int(doc.get("selected_recipients") or 0),
        sent_count=int(doc.get("sent_count") or 0),
        failed_count=int(doc.get("failed_count") or 0),
        pending_count=int(doc.get("pending_count") or 0),
        bounced_count=int(doc.get("bounced_count") or 0),
        skipped_count=int(doc.get("skipped_count") or 0),
        progress_percentage=float(doc.get("progress_percentage") or 0.0),
        pause_reason=doc.get("pause_reason"),
        scheduled_at=ensure_utc(doc["scheduled_at"]) if doc.get("scheduled_at") else None,
        started_at=ensure_utc(doc["started_at"]) if doc.get("started_at") else None,
        completed_at=ensure_utc(doc["completed_at"]) if doc.get("completed_at") else None,
        created_at=ensure_utc(doc["created_at"]),
        updated_at=ensure_utc(doc.get("updated_at") or doc["created_at"]),
    )


def serialize_recipient(doc: dict[str, Any]) -> CampaignRecipientItem:
    return CampaignRecipientItem(
        id=str(doc["_id"]),
        campaign_id=str(doc["campaign_id"]),
        row_number=int(doc.get("row_number") or 0),
        raw_email=doc.get("raw_email"),
        normalized_email=str(doc.get("normalized_email") or ""),
        name=doc.get("name"),
        company=doc.get("company"),
        designation=doc.get("designation"),
        recipient_data={str(k): str(v) for k, v in (doc.get("recipient_data") or {}).items()},
        validation_status=CampaignRecipientValidationStatus(doc["validation_status"]),
        validation_reason=doc.get("validation_reason"),
        selected=bool(doc.get("selected", False)),
        status=CampaignRecipientStatus(doc["status"]),
        delivery_status=DeliveryStatus(doc.get("delivery_status") or DeliveryStatus.UNKNOWN),
        attempt_count=int(doc.get("attempt_count") or 0),
        provider_message_id=doc.get("provider_message_id"),
        error_category=(
            CampaignErrorCategory(doc["error_category"]) if doc.get("error_category") else None
        ),
        error_message=doc.get("error_message"),
        last_attempt_at=ensure_utc(doc["last_attempt_at"]) if doc.get("last_attempt_at") else None,
        sent_at=ensure_utc(doc["sent_at"]) if doc.get("sent_at") else None,
        personalized_subject=doc.get("personalized_subject"),
        personalized_body_preview=doc.get("personalized_body_preview"),
    )


class CampaignService:
    """Coordinates campaign CRUD, spreadsheet import, validation, previews, controls, analytics, and suppressions."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database
        self.campaign_repo = CampaignRepository(database)
        self.recipient_repo = CampaignRecipientRepository(database)
        self.delivery_repo = CampaignDeliveryRepository(database)
        self.job_repo = CampaignJobRepository(database)
        self.import_repo = CampaignImportRepository(database)
        self.suppression_repo = SuppressionRepository(database)
        self.account_repo = EmailAccountRepository(database)
        self.doc_repo = DocumentRepository(database)
        self.parser = SpreadsheetParserService()
        self.validator = RecipientValidationService()

    @property
    def db(self) -> Database:
        return self._override_db if self._override_db is not None else require_database()

    def _require_campaign(self, workspace_id: str, owner_user_id: str, campaign_id: str) -> dict[str, Any]:
        doc = self.campaign_repo.find_owned_campaign(workspace_id, owner_user_id, campaign_id)
        if doc is None:
            raise CampaignError(
                "Campaign not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="CAMPAIGN_NOT_FOUND",
            )
        return doc

    def _validate_sender_account(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        account_id: str | None,
        require_connected: bool = False,
    ) -> dict[str, Any] | None:
        if not account_id:
            if require_connected:
                raise CampaignError(
                    "Please select a connected sender email account.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    error_code="SENDER_ACCOUNT_REQUIRED",
                )
            return None

        acc = self.account_repo.find_account_with_credentials(workspace_id, account_id)
        if acc is None or str(acc.get("owner_user_id")) != owner_user_id:
            raise CampaignError(
                "Selected email account does not belong to your workspace.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="SENDER_ACCOUNT_FORBIDDEN",
            )
        if require_connected and EmailAccountStatus(acc["account_status"]) != EmailAccountStatus.CONNECTED:
            raise CampaignError(
                "Selected email account is disconnected or requires reauthorization.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="EMAIL_ACCOUNT_REAUTH_REQUIRED",
            )
        return acc

    def _validate_attachments(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        attachment_ids: list[str],
    ) -> list[str]:
        if not attachment_ids:
            return []
        found = self.doc_repo.find_available_by_ids_in_workspace(
            workspace_id, attachment_ids
        )
        by_id = {
            str(d["_id"]): d
            for d in found
            if str(d.get("owner_user_id") or "") == owner_user_id
        }
        for doc_id in attachment_ids:
            if doc_id not in by_id:
                raise CampaignError(
                    f"Attachment document '{doc_id}' is unavailable or does not belong to your workspace.",
                    status_code=status.HTTP_404_NOT_FOUND,
                    error_code="ATTACHMENT_NOT_FOUND",
                )
        return attachment_ids

    def parse_spreadsheet_import(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        filename: str,
        content_type: str | None,
        content: bytes,
    ) -> SpreadsheetImportData:
        parsed = self.parser.parse_upload(
            filename=filename,
            content_type=content_type,
            content=content,
        )
        now = utc_now()
        import_id = str(uuid4())
        self.import_repo.save_import_batch(
            {
                "_id": import_id,
                "workspace_id": workspace_id,
                "owner_user_id": owner_user_id,
                "filename": parsed["filename"],
                "file_format": parsed["file_format"],
                "sheet_names": parsed["sheet_names"],
                "selected_sheets": parsed["selected_sheets"],
                "sheets": parsed["sheets"],
                "created_at": now,
                "updated_at": now,
                "expires_at": now + timedelta(hours=24),
            }
        )
        return SpreadsheetImportData(
            import_id=import_id,
            filename=parsed["filename"],
            file_format=parsed["file_format"],
            sheet_names=parsed["sheet_names"],
            selected_sheets=parsed["selected_sheets"],
            headers=parsed["headers"],
            detected_mapping=parsed["detected_mapping"],
            mapping_uncertain=parsed["mapping_uncertain"],
            available_placeholders=parsed["available_placeholders"],
            total_rows=parsed["total_rows"],
            sample_rows=parsed["sample_rows"],
        )

    def switch_import_sheets(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        import_id: str,
        selected_sheets: list[str],
    ) -> SpreadsheetImportData:
        batch = self.import_repo.find_import(workspace_id, owner_user_id, import_id)
        if batch is None:
            raise CampaignError(
                "Uploaded spreadsheet batch expired or not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="IMPORT_BATCH_NOT_FOUND",
            )
        parsed = self.parser.build_preview_from_sheets(
            filename=str(batch["filename"]),
            file_format=str(batch["file_format"]),
            sheets=dict(batch["sheets"]),
            selected_sheets=selected_sheets,
        )
        self.import_repo.update_selected_sheets(workspace_id, import_id, parsed["selected_sheets"])
        return SpreadsheetImportData(
            import_id=import_id,
            filename=parsed["filename"],
            file_format=parsed["file_format"],
            sheet_names=parsed["sheet_names"],
            selected_sheets=parsed["selected_sheets"],
            headers=parsed["headers"],
            detected_mapping=parsed["detected_mapping"],
            mapping_uncertain=parsed["mapping_uncertain"],
            available_placeholders=parsed["available_placeholders"],
            total_rows=parsed["total_rows"],
            sample_rows=parsed["sample_rows"],
        )

    def create_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        payload: CampaignCreateRequest,
        client_ip: str | None = None,
    ) -> CampaignItem:
        acc = self._validate_sender_account(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            account_id=payload.sender_account_id,
            require_connected=False,
        )
        att_ids = self._validate_attachments(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            attachment_ids=payload.attachment_ids,
        )
        body = (
            sanitize_html_content(payload.body_template)
            if payload.body_format == EmailBodyType.HTML
            else payload.body_template
        )
        now = utc_now()
        camp_id = str(uuid4())
        doc = {
            "_id": camp_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "campaign_name": payload.campaign_name,
            "sender_account_id": str(acc["_id"]) if acc else None,
            "sender_email": acc.get("email_address") if acc else None,
            "sender_provider": str(acc["provider"]) if acc else None,
            "subject_template": payload.subject_template,
            "body_template": body,
            "body_format": str(payload.body_format),
            "attachment_ids": att_ids,
            "campaign_type": str(payload.campaign_type),
            "sending_mode": str(payload.sending_mode),
            "unsubscribe_enabled": payload.unsubscribe_enabled,
            "permission_confirmed": payload.permission_confirmed,
            "batch_size": payload.batch_size,
            "rate_per_minute": payload.rate_per_minute,
            "status": str(CampaignStatus.DRAFT),
            "available_placeholders": ["name", "email", "company", "designation"],
            "total_recipients": 0,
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
            "progress_percentage": 0.0,
            "pause_reason": None,
            "scheduled_at": payload.scheduled_at,
            "started_at": None,
            "completed_at": None,
            "is_deleted": False,
            "deleted_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.campaign_repo.create_campaign(doc)
        log_security_event(
            "campaign.created",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=camp_id,
            ip=client_ip,
        )
        return serialize_campaign(doc)

    def update_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        payload: CampaignUpdateRequest,
    ) -> CampaignItem:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        if CampaignStatus(camp["status"]) not in {
            CampaignStatus.DRAFT,
            CampaignStatus.VALIDATED,
            CampaignStatus.PAUSED,
        }:
            raise CampaignError(
                "Only draft, validated, or paused campaigns can be edited.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CAMPAIGN_NOT_EDITABLE",
            )
        updates: dict[str, Any] = {}
        data = payload.model_dump(exclude_unset=True)
        if "sender_account_id" in data:
            acc = self._validate_sender_account(
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                account_id=data["sender_account_id"],
                require_connected=False,
            )
            updates["sender_account_id"] = str(acc["_id"]) if acc else None
            updates["sender_email"] = acc.get("email_address") if acc else None
            updates["sender_provider"] = str(acc["provider"]) if acc else None
        if "attachment_ids" in data and data["attachment_ids"] is not None:
            updates["attachment_ids"] = self._validate_attachments(
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                attachment_ids=list(data["attachment_ids"]),
            )
        target_format = EmailBodyType(data.get("body_format") or camp.get("body_format") or EmailBodyType.HTML)
        if "body_template" in data and data["body_template"] is not None:
            updates["body_template"] = (
                sanitize_html_content(data["body_template"])
                if target_format == EmailBodyType.HTML
                else data["body_template"]
            )
        for field in (
            "campaign_name",
            "subject_template",
            "body_format",
            "campaign_type",
            "sending_mode",
            "unsubscribe_enabled",
            "batch_size",
            "rate_per_minute",
            "scheduled_at",
            "permission_confirmed",
        ):
            if field in data:
                val = data[field]
                updates[field] = str(val) if field in {"body_format", "campaign_type", "sending_mode"} else val

        updated = self.campaign_repo.update_campaign_fields(
            workspace_id, owner_user_id, campaign_id, updates
        )
        return serialize_campaign(updated or camp)

    def list_campaigns(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        page: int = 1,
        limit: int = 10,
        search: str | None = None,
        status_filter: str = "all",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> CampaignListData:
        docs, total, total_pages = self.campaign_repo.list_campaigns_paginated(
            workspace_id,
            owner_user_id=owner_user_id,
            page=page,
            limit=limit,
            search=search,
            status_filter=status_filter,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        stats = self.campaign_repo.get_dashboard_stats(workspace_id, owner_user_id)
        return CampaignListData(
            items=[serialize_campaign(d) for d in docs],
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
            stats=CampaignDashboardStats(**stats),
        )

    def get_campaign(self, *, workspace_id: str, owner_user_id: str, campaign_id: str) -> CampaignItem:
        return serialize_campaign(self._require_campaign(workspace_id, owner_user_id, campaign_id))

    def delete_draft(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        client_ip: str | None = None,
    ) -> None:
        self._require_campaign(workspace_id, owner_user_id, campaign_id)
        ok = self.campaign_repo.soft_delete_draft(workspace_id, owner_user_id, campaign_id)
        if not ok:
            raise CampaignError(
                "Only draft or validated campaigns can be deleted.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CANNOT_DELETE_ACTIVE_CAMPAIGN",
            )
        self.recipient_repo.delete_for_campaign(workspace_id, campaign_id)
        log_security_event(
            "campaign.deleted",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=campaign_id,
            ip=client_ip,
        )

    def duplicate_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
    ) -> CampaignItem:
        """Clone campaign settings & recipient list into a fresh DRAFT without copying historical sends."""
        src = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        now = utc_now()
        new_id = str(uuid4())
        new_doc = {
            "_id": new_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "campaign_name": f"{src['campaign_name']} (Copy)"[:150],
            "sender_account_id": src.get("sender_account_id"),
            "sender_email": src.get("sender_email"),
            "sender_provider": src.get("sender_provider"),
            "subject_template": src.get("subject_template") or "",
            "body_template": src.get("body_template") or "",
            "body_format": src.get("body_format") or str(EmailBodyType.HTML),
            "attachment_ids": list(src.get("attachment_ids") or []),
            "campaign_type": src.get("campaign_type") or str(CampaignType.MARKETING),
            "sending_mode": src.get("sending_mode") or str(CampaignSendingMode.INDIVIDUAL),
            "unsubscribe_enabled": bool(src.get("unsubscribe_enabled", True)),
            "permission_confirmed": False,
            "batch_size": int(src.get("batch_size") or 20),
            "rate_per_minute": int(src.get("rate_per_minute") or 30),
            "status": str(CampaignStatus.DRAFT),
            "available_placeholders": list(src.get("available_placeholders") or []),
            "total_recipients": 0,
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
            "progress_percentage": 0.0,
            "pause_reason": None,
            "scheduled_at": None,
            "started_at": None,
            "completed_at": None,
            "is_deleted": False,
            "deleted_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.campaign_repo.create_campaign(new_doc)

        # Clone recipient rows resetting all delivery status & checking current suppression list
        suppressed = self.suppression_repo.get_suppressed_set(workspace_id)
        old_rows = self.recipient_repo.find_many_in_workspace(
            workspace_id,
            {"campaign_id": campaign_id, "validation_status": str(CampaignRecipientValidationStatus.VALID)},
            sort=[("row_number", 1)],
        )
        cloned: list[dict[str, Any]] = []
        for idx, r in enumerate(old_rows, start=1):
            norm_email = str(r["normalized_email"])
            is_sup = norm_email in suppressed
            cloned.append(
                {
                    "_id": str(uuid4()),
                    "campaign_id": new_id,
                    "workspace_id": workspace_id,
                    "owner_user_id": owner_user_id,
                    "row_number": idx,
                    "raw_email": r.get("raw_email"),
                    "normalized_email": norm_email,
                    "name": r.get("name"),
                    "company": r.get("company"),
                    "designation": r.get("designation"),
                    "recipient_data": dict(r.get("recipient_data") or {}),
                    "validation_status": (
                        str(CampaignRecipientValidationStatus.SUPPRESSED)
                        if is_sup
                        else str(CampaignRecipientValidationStatus.VALID)
                    ),
                    "validation_reason": "Recipient suppressed." if is_sup else None,
                    "selected": not is_sup,
                    "status": str(CampaignRecipientStatus.SUPPRESSED if is_sup else CampaignRecipientStatus.PENDING),
                    "delivery_status": str(DeliveryStatus.UNKNOWN),
                    "attempt_count": 0,
                    "next_retry_at": None,
                    "provider_message_id": None,
                    "idempotency_key": None,
                    "error_category": None,
                    "error_message": None,
                    "personalized_subject": None,
                    "personalized_body": None,
                    "personalized_body_preview": None,
                    "last_attempt_at": None,
                    "sent_at": None,
                    "created_at": now,
                    "updated_at": now,
                }
            )
        self.recipient_repo.insert_many_recipients(cloned)
        updated = self._refresh_campaign_counts(workspace_id, owner_user_id, new_id)
        return serialize_campaign(updated)

    def _refresh_campaign_counts(self, workspace_id: str, owner_user_id: str, campaign_id: str) -> dict[str, Any]:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        counts = self.recipient_repo.get_counts(workspace_id, campaign_id)
        updates: dict[str, Any] = dict(counts)
        if CampaignStatus(camp["status"]) in {CampaignStatus.DRAFT, CampaignStatus.VALIDATED}:
            updates["status"] = (
                str(CampaignStatus.VALIDATED) if counts["selected_recipients"] > 0 else str(CampaignStatus.DRAFT)
            )
        return self.campaign_repo.update_campaign_fields(workspace_id, owner_user_id, campaign_id, updates) or camp

    def apply_import_to_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        payload: CampaignImportRecipientsRequest,
    ) -> CampaignImportApplyData:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        if CampaignStatus(camp["status"]) not in {CampaignStatus.DRAFT, CampaignStatus.VALIDATED}:
            raise CampaignError(
                "Recipients can only be imported into draft or validated campaigns.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CAMPAIGN_NOT_EDITABLE",
            )
        batch = self.import_repo.find_import(workspace_id, owner_user_id, payload.import_id)
        if batch is None:
            raise CampaignError(
                "Spreadsheet import batch expired or not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="IMPORT_BATCH_NOT_FOUND",
            )

        chosen_sheets = payload.selected_sheets or list(batch.get("selected_sheets") or [])
        parsed = self.parser.build_preview_from_sheets(
            filename=str(batch["filename"]),
            file_format=str(batch["file_format"]),
            sheets=dict(batch["sheets"]),
            selected_sheets=chosen_sheets,
        )
        headers: list[str] = parsed["headers"]
        if payload.email_column not in headers:
            raise CampaignError(
                f"Mapped email column '{payload.email_column}' was not found in selected worksheet headers.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_COLUMN_MAPPING",
            )

        rows: list[dict[str, str]] = parsed["rows"]
        suppressed = self.suppression_repo.get_suppressed_set(workspace_id)
        start_row = 1
        if payload.replace_existing:
            self.recipient_repo.delete_for_campaign(workspace_id, campaign_id)
        else:
            existing_counts = self.recipient_repo.get_counts(workspace_id, campaign_id)
            start_row = existing_counts["total_recipients"] + 1

        docs, _ = self.validator.build_recipient_documents(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            campaign_id=campaign_id,
            rows=rows,
            email_column=payload.email_column,
            name_column=payload.name_column,
            company_column=payload.company_column,
            designation_column=payload.designation_column,
            custom_columns=payload.custom_columns or parsed["placeholder_map"],
            suppressed_emails=suppressed,
            exclude_duplicates=payload.exclude_duplicates,
            start_row_number=start_row,
        )
        self.recipient_repo.insert_many_recipients(docs)
        self.campaign_repo.update_campaign_fields(
            workspace_id,
            owner_user_id,
            campaign_id,
            {"available_placeholders": parsed["available_placeholders"]},
        )
        updated_camp = self._refresh_campaign_counts(workspace_id, owner_user_id, campaign_id)
        validation = self.validate_campaign(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            campaign_id=campaign_id,
        )
        return CampaignImportApplyData(
            campaign=serialize_campaign(updated_camp),
            validation=validation,
        )

    def add_manual_recipient(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        payload: ManualRecipientRequest,
    ) -> CampaignRecipientItem:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        if CampaignStatus(camp["status"]) not in {CampaignStatus.DRAFT, CampaignStatus.VALIDATED}:
            raise CampaignError(
                "Recipients can only be added to draft or validated campaigns.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CAMPAIGN_NOT_EDITABLE",
            )
        ok, norm_email, err = validate_recipient_email_syntax(payload.email)
        if not ok:
            raise CampaignError(
                err or "Invalid recipient email address.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_RECIPIENT",
            )

        existing = self.recipient_repo.find_one_in_workspace(
            workspace_id,
            {"campaign_id": campaign_id, "normalized_email": norm_email},
        )
        if existing is not None:
            raise CampaignError(
                f"Recipient '{norm_email}' already exists in this campaign.",
                status_code=status.HTTP_409_CONFLICT,
                error_code="DUPLICATE_RECIPIENT",
            )

        suppressed = self.suppression_repo.is_suppressed(workspace_id, norm_email)
        counts = self.recipient_repo.get_counts(workspace_id, campaign_id)
        now = utc_now()
        row_data = {
            **{k.lower(): str(v).strip() for k, v in payload.custom_fields.items()},
            "email": norm_email,
            "name": (payload.name or "").strip(),
            "company": (payload.company or "").strip(),
            "designation": (payload.designation or "").strip(),
        }
        doc = {
            "_id": str(uuid4()),
            "campaign_id": campaign_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "row_number": counts["total_recipients"] + 1,
            "raw_email": payload.email.strip(),
            "normalized_email": norm_email,
            "name": (payload.name or "").strip() or None,
            "company": (payload.company or "").strip() or None,
            "designation": (payload.designation or "").strip() or None,
            "recipient_data": row_data,
            "validation_status": (
                str(CampaignRecipientValidationStatus.SUPPRESSED)
                if suppressed
                else str(CampaignRecipientValidationStatus.VALID)
            ),
            "validation_reason": "Recipient suppressed." if suppressed else None,
            "selected": not suppressed,
            "status": str(CampaignRecipientStatus.SUPPRESSED if suppressed else CampaignRecipientStatus.PENDING),
            "delivery_status": str(DeliveryStatus.UNKNOWN),
            "attempt_count": 0,
            "next_retry_at": None,
            "provider_message_id": None,
            "idempotency_key": None,
            "error_category": None,
            "error_message": None,
            "personalized_subject": None,
            "personalized_body": None,
            "personalized_body_preview": None,
            "last_attempt_at": None,
            "sent_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.recipient_repo.insert_one_recipient(doc)
        self._refresh_campaign_counts(workspace_id, owner_user_id, campaign_id)
        return serialize_recipient(doc)

    def apply_recipient_action(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        payload: BulkRecipientActionRequest,
    ) -> CampaignItem:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        if CampaignStatus(camp["status"]) not in {CampaignStatus.DRAFT, CampaignStatus.VALIDATED}:
            raise CampaignError(
                "Recipients can only be modified on draft or validated campaigns.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CAMPAIGN_NOT_EDITABLE",
            )
        if payload.action == "select":
            self.recipient_repo.bulk_update_selection(workspace_id, campaign_id, payload.recipient_ids, True)
        elif payload.action == "deselect":
            self.recipient_repo.bulk_update_selection(workspace_id, campaign_id, payload.recipient_ids, False)
        elif payload.action == "remove":
            self.recipient_repo.delete_recipients(workspace_id, campaign_id, payload.recipient_ids)
        updated = self._refresh_campaign_counts(workspace_id, owner_user_id, campaign_id)
        return serialize_campaign(updated)

    def list_recipients(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        page: int = 1,
        limit: int = 20,
        search: str | None = None,
        validation_status: str = "all",
        status_filter: str = "all",
        sort_by: str = "row_number",
        sort_order: str = "asc",
    ) -> CampaignRecipientPage:
        self._require_campaign(workspace_id, owner_user_id, campaign_id)
        docs, total, total_pages = self.recipient_repo.list_recipients_paginated(
            workspace_id,
            campaign_id=campaign_id,
            page=page,
            limit=limit,
            search=search,
            validation_filter=validation_status,
            status_filter=status_filter,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return CampaignRecipientPage(
            items=[serialize_recipient(d) for d in docs],
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
        )

    def export_recipients_csv(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        mode: str = "all",
    ) -> tuple[str, str]:
        """Export cleaned recipients, invalid records, or full report CSV with formula protection."""
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        extra: dict[str, Any] = {"campaign_id": campaign_id}
        if mode == "clean":
            extra["validation_status"] = str(CampaignRecipientValidationStatus.VALID)
            extra["selected"] = True
        elif mode == "invalid":
            extra["validation_status"] = {
                "$in": [
                    str(CampaignRecipientValidationStatus.INVALID),
                    str(CampaignRecipientValidationStatus.DUPLICATE),
                    str(CampaignRecipientValidationStatus.MISSING_EMAIL),
                    str(CampaignRecipientValidationStatus.SUPPRESSED),
                ]
            }
        rows = self.recipient_repo.find_many_in_workspace(workspace_id, extra, sort=[("row_number", 1)])

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Row",
                "Name",
                "Email",
                "Company",
                "Designation",
                "Validation Status",
                "Validation Reason",
                "Send Status",
                "Attempts",
                "Provider Message ID",
                "Error Category",
                "Error Message",
                "Sent At",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    r.get("row_number") or 0,
                    sanitize_csv_cell(r.get("name") or ""),
                    sanitize_csv_cell(r.get("raw_email") or r.get("normalized_email") or ""),
                    sanitize_csv_cell(r.get("company") or ""),
                    sanitize_csv_cell(r.get("designation") or ""),
                    sanitize_csv_cell(r.get("validation_status") or ""),
                    sanitize_csv_cell(r.get("validation_reason") or ""),
                    sanitize_csv_cell(r.get("status") or ""),
                    int(r.get("attempt_count") or 0),
                    sanitize_csv_cell(r.get("provider_message_id") or ""),
                    sanitize_csv_cell(r.get("error_category") or ""),
                    sanitize_csv_cell(r.get("error_message") or ""),
                    r["sent_at"].isoformat() if r.get("sent_at") else "",
                ]
            )
        safe_slug = "".join(ch if ch.isalnum() else "-" for ch in camp["campaign_name"].lower()).strip("-") or "campaign"
        return buf.getvalue(), f"{safe_slug}-{mode}-recipients.csv"

    def validate_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
    ) -> CampaignValidationSummary:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        counts = self.recipient_repo.get_counts(workspace_id, campaign_id)
        warnings: list[CampaignValidationWarning] = []

        subj = str(camp.get("subject_template") or "").strip()
        body = str(camp.get("body_template") or "").strip()
        if not subj:
            warnings.append(
                CampaignValidationWarning(
                    code="EMPTY_SUBJECT",
                    severity="error",
                    message="Email subject template is empty.",
                )
            )
        if not body:
            warnings.append(
                CampaignValidationWarning(
                    code="EMPTY_BODY",
                    severity="error",
                    message="Email body template is empty.",
                )
            )

        sender_id = camp.get("sender_account_id")
        acc = (
            self.account_repo.find_account_with_credentials(workspace_id, str(sender_id))
            if sender_id
            else None
        )
        if (
            acc is None
            or str(acc.get("owner_user_id")) != owner_user_id
            or EmailAccountStatus(acc["account_status"]) != EmailAccountStatus.CONNECTED
        ):
            warnings.append(
                CampaignValidationWarning(
                    code="DISCONNECTED_SENDER_ACCOUNT",
                    severity="error",
                    message="Select an active, connected Gmail, Outlook, or SMTP account before sending.",
                )
            )

        if counts["selected_recipients"] == 0:
            warnings.append(
                CampaignValidationWarning(
                    code="NO_SELECTED_RECIPIENTS",
                    severity="error",
                    message="No valid selected recipients are available for sending.",
                )
            )

        placeholders = list(camp.get("available_placeholders") or [])
        unresolved = find_unresolved_placeholders(
            subject_template=subj,
            body_template=body,
            available_placeholders=placeholders,
        )
        if unresolved:
            warnings.append(
                CampaignValidationWarning(
                    code="UNRESOLVED_PLACEHOLDERS",
                    severity="warning",
                    message=f"Unknown placeholder(s): {', '.join(unresolved)}. Add a default fallback like {{{{field | default: \"there\"}}}}.",
                )
            )

        uses_name = "name" in extract_template_placeholders(f"{subj}\n{body}")
        if uses_name and counts["selected_recipients"] > 0:
            missing_name_cnt = self.recipient_repo.count_in_workspace(
                workspace_id,
                {
                    "campaign_id": campaign_id,
                    "validation_status": str(CampaignRecipientValidationStatus.VALID),
                    "selected": True,
                    "$or": [{"name": None}, {"name": ""}],
                },
            )
            if missing_name_cnt > 0:
                warnings.append(
                    CampaignValidationWarning(
                        code="MISSING_RECIPIENT_NAMES",
                        severity="warning",
                        message=f"{missing_name_cnt} selected recipient(s) are missing a Name value; consider adding a fallback.",
                    )
                )

        if (
            str(camp.get("campaign_type") or CampaignType.MARKETING) == str(CampaignType.MARKETING)
            and not bool(camp.get("unsubscribe_enabled", True))
        ):
            warnings.append(
                CampaignValidationWarning(
                    code="MISSING_UNSUBSCRIBE",
                    severity="warning",
                    message="Marketing campaigns should include an unsubscribe mechanism.",
                )
            )

        if counts["selected_recipients"] >= 250:
            warnings.append(
                CampaignValidationWarning(
                    code="LARGE_RECIPIENT_LIST",
                    severity="warning",
                    message=f"Large campaign ({counts['selected_recipients']} recipients) will dispatch in rate-limited batches according to provider quotas.",
                )
            )

        has_blocking_error = any(w.severity == "error" for w in warnings)
        return CampaignValidationSummary(
            total_rows=counts["total_recipients"],
            valid_emails=counts["valid_recipients"],
            invalid_emails=counts["invalid_recipients"],
            duplicate_emails=counts["duplicate_recipients"],
            missing_email=counts["missing_email_count"],
            suppressed_emails=counts["suppressed_count"],
            selected_count=counts["selected_recipients"],
            unresolved_placeholders=unresolved,
            warnings=warnings,
            ready_to_send=not has_blocking_error,
        )

    def preview_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        index: int = 0,
    ) -> CampaignPreviewData:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        validation = self.validate_campaign(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            campaign_id=campaign_id,
        )
        rec, total_sel = self.recipient_repo.find_valid_selected_by_index(
            workspace_id, campaign_id, index
        )
        preview_item: CampaignPreviewItem | None = None
        clamped_idx = max(0, min(index, total_sel - 1)) if total_sel > 0 else 0
        if rec is not None:
            unsub_url = None
            if bool(camp.get("unsubscribe_enabled", True)):
                tok = create_unsubscribe_token(
                    workspace_id=workspace_id,
                    email=str(rec["normalized_email"]),
                    campaign_id=campaign_id,
                )
                unsub_url = build_unsubscribe_url(tok)
            is_mkt = str(camp.get("campaign_type") or CampaignType.MARKETING) == str(CampaignType.MARKETING)
            body_format = EmailBodyType(camp.get("body_format") or EmailBodyType.HTML)
            rendered = render_template_for_recipient(
                subject_template=str(camp.get("subject_template") or ""),
                body_template=str(camp.get("body_template") or ""),
                body_format=body_format,
                recipient_data=dict(rec.get("recipient_data") or {}),
                available_placeholders=list(camp.get("available_placeholders") or []),
                unsubscribe_url=unsub_url,
                append_unsubscribe_footer=bool(camp.get("unsubscribe_enabled", True)) and is_mkt,
            )
            preview_item = CampaignPreviewItem(
                recipient_id=str(rec["_id"]),
                recipient_email=str(rec["normalized_email"]),
                recipient_name=rec.get("name"),
                rendered_subject=rendered.subject,
                rendered_body=rendered.body,
                body_format=body_format,
                unresolved_placeholders=rendered.unresolved_placeholders,
                missing_fields=rendered.missing_fields,
            )

        return CampaignPreviewData(
            campaign_id=campaign_id,
            sending_mode=CampaignSendingMode(camp.get("sending_mode") or CampaignSendingMode.INDIVIDUAL),
            total_valid_selected=total_sel,
            index=clamped_idx,
            recipient=preview_item,
            available_placeholders=list(camp.get("available_placeholders") or []),
            unresolved_placeholders=validation.unresolved_placeholders,
            warnings=validation.warnings,
        )

    def confirm_and_start_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        payload: CampaignSendConfirmRequest,
        client_ip: str | None = None,
    ) -> CampaignItem:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        if CampaignStatus(camp["status"]) not in {CampaignStatus.DRAFT, CampaignStatus.VALIDATED}:
            raise CampaignError(
                "Campaign has already been started or finished.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CAMPAIGN_ALREADY_STARTED",
            )
        validation = self.validate_campaign(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            campaign_id=campaign_id,
        )
        blocking = [w.message for w in validation.warnings if w.severity == "error"]
        if blocking:
            raise CampaignError(
                blocking[0],
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CAMPAIGN_VALIDATION_FAILED",
            )
        self._validate_attachments(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            attachment_ids=list(camp.get("attachment_ids") or []),
        )

        self.recipient_repo.requeue_selected_recipients(workspace_id, campaign_id)
        eligible_rows = self.recipient_repo.find_many_in_workspace(
            workspace_id,
            {
                "campaign_id": campaign_id,
                "validation_status": str(CampaignRecipientValidationStatus.VALID),
                "selected": True,
            },
        )
        self.delivery_repo.ensure_delivery_jobs_for_recipients(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            campaign_id=campaign_id,
            sender_account_id=camp.get("sender_account_id"),
            provider=camp.get("sender_provider"),
            recipients=eligible_rows,
            initial_status=CampaignRecipientStatus.QUEUED,
        )
        scheduled_at = payload.scheduled_at or camp.get("scheduled_at")
        now = utc_now()
        if scheduled_at is not None:
            scheduled_at = ensure_utc(scheduled_at)
            if scheduled_at <= now - timedelta(minutes=1):
                raise CampaignError(
                    "Scheduled send time must be in the future.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    error_code="INVALID_SCHEDULE_TIME",
                )
        target_status = (
            CampaignStatus.SCHEDULED
            if scheduled_at and scheduled_at > now
            else CampaignStatus.QUEUED
        )
        self.job_repo.upsert_job(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            campaign_id=campaign_id,
            status=CampaignJobStatus.QUEUED,
            total_count=validation.selected_count,
            batch_size=int(camp.get("batch_size") or 20),
            rate_per_minute=int(camp.get("rate_per_minute") or 30),
            scheduled_at=scheduled_at,
        )
        updated = self.campaign_repo.update_campaign_fields(
            workspace_id,
            owner_user_id,
            campaign_id,
            {
                "status": str(target_status),
                "permission_confirmed": True,
                "scheduled_at": scheduled_at,
                "pause_reason": None,
                "pending_count": validation.selected_count,
            },
        )
        record_workspace_activity(
            self.db,
            workspace_id=workspace_id,
            activity_type="campaign.queued",
            description=f"Queued campaign '{camp['campaign_name']}' for {validation.selected_count} recipient(s).",
        )
        log_security_event(
            "campaign.started",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=campaign_id,
            ip=client_ip,
        )
        return serialize_campaign(updated or camp)

    def pause_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        client_ip: str | None = None,
    ) -> CampaignItem:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        if CampaignStatus(camp["status"]) not in {
            CampaignStatus.QUEUED,
            CampaignStatus.SENDING,
            CampaignStatus.SCHEDULED,
        }:
            raise CampaignError(
                "Only queued, scheduled, or sending campaigns can be paused.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CANNOT_PAUSE_CAMPAIGN",
            )
        self.delivery_repo.cancel_pending_deliveries(workspace_id, campaign_id)
        job = self.job_repo.find_by_campaign(workspace_id, campaign_id)
        if job:
            self.job_repo.release_or_update_job(
                workspace_id,
                str(job["_id"]),
                status=CampaignJobStatus.PAUSED,
                processed_count=int(job.get("processed_count") or 0),
                last_error="Paused by user.",
            )
        updated = self.campaign_repo.update_campaign_fields(
            workspace_id,
            owner_user_id,
            campaign_id,
            {"status": str(CampaignStatus.PAUSED), "pause_reason": "Paused by user."},
        )
        log_security_event(
            "campaign.paused",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=campaign_id,
            ip=client_ip,
        )
        return serialize_campaign(updated or camp)

    def resume_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        client_ip: str | None = None,
    ) -> CampaignItem:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        if CampaignStatus(camp["status"]) != CampaignStatus.PAUSED:
            raise CampaignError(
                "Only paused campaigns can be resumed.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CANNOT_RESUME_CAMPAIGN",
            )
        self._validate_sender_account(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            account_id=camp.get("sender_account_id"),
            require_connected=True,
        )
        counts = self.recipient_repo.get_counts(workspace_id, campaign_id)
        scheduled_at = camp.get("scheduled_at")
        target_status = (
            CampaignStatus.SCHEDULED
            if scheduled_at and ensure_utc(scheduled_at) > utc_now()
            else CampaignStatus.QUEUED
        )
        self.job_repo.upsert_job(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            campaign_id=campaign_id,
            status=CampaignJobStatus.QUEUED,
            total_count=counts["selected_recipients"],
            batch_size=int(camp.get("batch_size") or 20),
            rate_per_minute=int(camp.get("rate_per_minute") or 30),
            scheduled_at=scheduled_at,
        )
        updated = self.campaign_repo.update_campaign_fields(
            workspace_id,
            owner_user_id,
            campaign_id,
            {"status": str(target_status), "pause_reason": None},
        )
        log_security_event(
            "campaign.resumed",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=campaign_id,
            ip=client_ip,
        )
        return serialize_campaign(updated or camp)

    def cancel_campaign(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        client_ip: str | None = None,
    ) -> CampaignItem:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        if CampaignStatus(camp["status"]) in {
            CampaignStatus.COMPLETED,
            CampaignStatus.COMPLETED_WITH_ERRORS,
            CampaignStatus.CANCELLED,
        }:
            raise CampaignError(
                "Campaign is already finished or cancelled.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="CANNOT_CANCEL_CAMPAIGN",
            )
        now = utc_now()
        self.recipient_repo.collection.update_many(
            self.recipient_repo._scope_filter(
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
        self.delivery_repo.cancel_pending_deliveries(workspace_id, campaign_id)
        job = self.job_repo.find_by_campaign(workspace_id, campaign_id)
        if job:
            self.job_repo.release_or_update_job(
                workspace_id,
                str(job["_id"]),
                status=CampaignJobStatus.CANCELLED,
                processed_count=int(job.get("processed_count") or 0),
                last_error="Cancelled by user.",
            )
        counts = self.recipient_repo.get_counts(workspace_id, campaign_id)
        updated = self.campaign_repo.update_campaign_fields(
            workspace_id,
            owner_user_id,
            campaign_id,
            {
                **counts,
                "status": str(CampaignStatus.CANCELLED),
                "completed_at": now,
                "pause_reason": "Cancelled by user.",
            },
        )
        log_security_event(
            "campaign.cancelled",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=campaign_id,
            ip=client_ip,
        )
        return serialize_campaign(updated or camp)

    def retry_failed_recipients(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        recipient_ids: list[str] | None = None,
        client_ip: str | None = None,
    ) -> CampaignItem:
        """Requeue eligible failed recipients without retrying invalid/bounced/suppressed addresses."""
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        self._validate_sender_account(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            account_id=camp.get("sender_account_id"),
            require_connected=True,
        )
        now = utc_now()
        query: dict[str, Any] = {
            "campaign_id": campaign_id,
            "status": str(CampaignRecipientStatus.FAILED),
            "validation_status": str(CampaignRecipientValidationStatus.VALID),
            "error_category": {"$nin": list(_PERMANENT_NON_RETRYABLE_ERRORS)},
            # Never auto-requeue rows that already obtained a provider message ID
            "$or": [
                {"provider_message_id": None},
                {"provider_message_id": {"$exists": False}},
                {"provider_message_id": ""},
            ],
        }
        if recipient_ids:
            query["_id"] = {"$in": recipient_ids}
        res = self.recipient_repo.collection.update_many(
            self.recipient_repo._scope_filter(workspace_id, query),
            {
                "$set": {
                    "status": str(CampaignRecipientStatus.QUEUED),
                    "next_retry_at": None,
                    "error_message": None,
                    "updated_at": now,
                }
            },
        )
        if res.modified_count == 0:
            raise CampaignError(
                "No eligible failed recipients are available for retry.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="NO_RETRYABLE_RECIPIENTS",
            )
        self.delivery_repo.requeue_failed_deliveries(
            workspace_id,
            campaign_id,
            recipient_ids=recipient_ids,
        )
        counts = self.recipient_repo.get_counts(workspace_id, campaign_id)
        self.job_repo.upsert_job(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            campaign_id=campaign_id,
            status=CampaignJobStatus.QUEUED,
            total_count=counts["selected_recipients"],
            batch_size=int(camp.get("batch_size") or 20),
            rate_per_minute=int(camp.get("rate_per_minute") or 30),
        )
        updated = self.campaign_repo.update_campaign_fields(
            workspace_id,
            owner_user_id,
            campaign_id,
            {
                **counts,
                "status": str(CampaignStatus.QUEUED),
                "completed_at": None,
                "pause_reason": None,
            },
        )
        log_security_event(
            "campaign.retry_queued",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=campaign_id,
            ip=client_ip,
            detail=f"requeued={res.modified_count}",
        )
        return serialize_campaign(updated or camp)

    def get_analytics(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
    ) -> CampaignAnalyticsData:
        camp = self._require_campaign(workspace_id, owner_user_id, campaign_id)
        rows = self.recipient_repo.find_many_in_workspace(
            workspace_id,
            {"campaign_id": campaign_id},
        )
        status_breakdown: dict[str, int] = {}
        error_breakdown: dict[str, int] = {}
        for r in rows:
            st = str(r.get("status") or "pending")
            status_breakdown[st] = status_breakdown.get(st, 0) + 1
            if r.get("error_category"):
                ec = str(r["error_category"])
                error_breakdown[ec] = error_breakdown.get(ec, 0) + 1

        job_doc = self.job_repo.find_by_campaign(workspace_id, campaign_id)
        job_summary = (
            CampaignJobSummary(
                job_id=str(job_doc["_id"]),
                campaign_id=campaign_id,
                status=CampaignJobStatus(job_doc["status"]),
                processed_count=int(job_doc.get("processed_count") or 0),
                total_count=int(job_doc.get("total_count") or 0),
                last_error=job_doc.get("last_error"),
                last_processed_at=(
                    ensure_utc(job_doc["last_processed_at"])
                    if job_doc.get("last_processed_at")
                    else None
                ),
            )
            if job_doc
            else None
        )
        return CampaignAnalyticsData(
            campaign=serialize_campaign(camp),
            job=job_summary,
            status_breakdown=status_breakdown,
            error_breakdown=error_breakdown,
        )

    def list_suppressions(self, *, workspace_id: str) -> list[SuppressionEntryItem]:
        docs = self.suppression_repo.list_suppressions(workspace_id)
        return [
            SuppressionEntryItem(
                id=str(d["_id"]),
                email=str(d["email"]),
                reason=SuppressionReason(d["reason"]),
                source=str(d["source"]),
                campaign_id=d.get("campaign_id"),
                created_at=ensure_utc(d["created_at"]),
            )
            for d in docs
        ]

    def add_suppression(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        payload: SuppressionCreateRequest,
    ) -> SuppressionEntryItem:
        ok, norm, err = validate_recipient_email_syntax(payload.email)
        if not ok:
            raise CampaignError(
                err or "Invalid email address.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_EMAIL",
            )
        doc = self.suppression_repo.upsert_suppression(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            email=norm,
            reason=payload.reason,
            source="manual_workspace",
        )
        return SuppressionEntryItem(
            id=str(doc["_id"]),
            email=str(doc["email"]),
            reason=SuppressionReason(doc["reason"]),
            source=str(doc["source"]),
            campaign_id=doc.get("campaign_id"),
            created_at=ensure_utc(doc["created_at"]),
        )

    def delete_suppression(self, *, workspace_id: str, suppression_id: str) -> None:
        if not self.suppression_repo.remove_suppression(workspace_id, suppression_id):
            raise CampaignError(
                "Suppression record not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="SUPPRESSION_NOT_FOUND",
            )

    def handle_public_unsubscribe(self, token: str) -> str:
        """Verify HMAC unsubscribe token and add email to workspace suppression list."""
        claims = verify_unsubscribe_token(token)
        if claims is None:
            raise CampaignError(
                "Invalid or expired unsubscribe link.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_UNSUBSCRIBE_TOKEN",
            )
        ws_id = claims["ws"]
        email = claims["em"]
        camp_id = claims["cid"]
        camp = self.campaign_repo.find_one_in_workspace(ws_id, {"_id": camp_id}) if camp_id else None
        owner_id = str(camp["owner_user_id"]) if camp else ws_id
        self.suppression_repo.upsert_suppression(
            workspace_id=ws_id,
            owner_user_id=owner_id,
            email=email,
            reason=SuppressionReason.UNSUBSCRIBED,
            source="unsubscribe_link",
            campaign_id=camp_id or None,
        )
        # Suppress any pending/queued recipients for that email in workspace
        self.recipient_repo.collection.update_many(
            self.recipient_repo._scope_filter(
                ws_id,
                {
                    "normalized_email": email,
                    "status": {
                        "$in": [
                            str(CampaignRecipientStatus.PENDING),
                            str(CampaignRecipientStatus.QUEUED),
                        ]
                    },
                },
            ),
            {
                "$set": {
                    "validation_status": str(CampaignRecipientValidationStatus.SUPPRESSED),
                    "selected": False,
                    "status": str(CampaignRecipientStatus.SUPPRESSED),
                    "updated_at": utc_now(),
                }
            },
        )
        log_security_event(
            "campaign.recipient_unsubscribed",
            workspace_id=ws_id,
            actor_user_id=None,
            target_id=camp_id or email,
        )
        return email
