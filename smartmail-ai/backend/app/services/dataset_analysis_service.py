"""Intelligent Excel/CSV dataset analysis, structured extraction, and deterministic querying."""

import re
from typing import Any
from uuid import uuid4

from pymongo.database import Database

from app.models.enums import (
    CampaignRecipientStatus,
    CampaignRecipientValidationStatus,
    CampaignSendingMode,
    CampaignStatus,
    EmailBodyType,
)
from app.repositories.campaign_repository import CampaignRecipientRepository, CampaignRepository
from app.repositories.email_account_repository import EmailAccountRepository
from app.repositories.rag_repository import (
    DatasetRecipientRepository,
    EnrichmentRecordRepository,
    UploadedDatasetRepository,
)
from app.repositories.suppression_repository import SuppressionRepository
from app.schemas.rag import (
    DatasetColumnMapping,
    DatasetCreateCampaignRequest,
    DatasetMappingUpdateRequest,
    DatasetQueryRequest,
    DatasetQueryResponseData,
    DatasetRecipientItem,
    DatasetRecipientPage,
    DatasetSummaryStats,
    RagError,
    UploadedDatasetItem,
)
from app.services.email_validation_service import sanitize_html_content
from app.services.recipient_validation_service import validate_recipient_email_syntax
from app.services.spreadsheet_parser_service import (
    SpreadsheetParserService,
    detect_column_mapping,
    sanitize_placeholder_key,
)
from app.utils.datetime import ensure_utc, utc_now

_INDUSTRY_ALIASES = {"industry", "sector", "domain", "vertical", "business type"}
_LOCATION_ALIASES = {"location", "city", "region", "state", "country", "address", "office"}


def _norm_header(raw: str) -> str:
    return re.sub(r"[\s_\-]+", " ", raw.strip().lower())


def detect_extended_column_mapping(headers: list[str]) -> tuple[DatasetColumnMapping, bool]:
    """Extend existing campaign column detection with industry and location."""
    base, uncertain = detect_column_mapping(headers)
    industry_col: str | None = None
    location_col: str | None = None
    for header in headers:
        norm = _norm_header(header)
        if industry_col is None and (norm in _INDUSTRY_ALIASES or "industry" in norm):
            industry_col = header
            continue
        if location_col is None and (norm in _LOCATION_ALIASES or "city" in norm or "location" in norm):
            location_col = header

    return (
        DatasetColumnMapping(
            email=base.email,
            name=base.name,
            company=base.company,
            designation=base.designation,
            industry=industry_col,
            location=location_col,
        ),
        uncertain,
    )


def _serialize_recipient(doc: dict[str, Any]) -> DatasetRecipientItem:
    return DatasetRecipientItem(
        id=str(doc["_id"]),
        dataset_id=str(doc["dataset_id"]),
        row_number=int(doc.get("row_number") or 0),
        email=doc.get("email"),
        name=doc.get("name"),
        company=doc.get("company"),
        designation=doc.get("designation"),
        industry=doc.get("industry"),
        location=doc.get("location"),
        structured_data={str(k): str(v) for k, v in (doc.get("structured_data") or {}).items()},
        validation_status=doc["validation_status"],
        validation_reason=doc.get("validation_reason"),
    )


def _serialize_dataset(doc: dict[str, Any], stats: dict[str, Any]) -> UploadedDatasetItem:
    mapping_raw = doc.get("column_mapping") or {}
    return UploadedDatasetItem(
        id=str(doc["_id"]),
        workspace_id=str(doc["workspace_id"]),
        owner_user_id=str(doc["owner_user_id"]),
        filename=str(doc["filename"]),
        file_type=doc["file_type"],
        sheet_names=list(doc.get("sheet_names") or []),
        selected_sheets=list(doc.get("selected_sheets") or []),
        headers=list(doc.get("headers") or []),
        column_mapping=DatasetColumnMapping(**mapping_raw),
        mapping_uncertain=bool(doc.get("mapping_uncertain", False)),
        available_placeholders=list(doc.get("available_placeholders") or []),
        processing_status=doc.get("processing_status") or "ready",
        stats=DatasetSummaryStats(**stats),
        created_at=ensure_utc(doc["created_at"]),
        updated_at=ensure_utc(doc.get("updated_at") or doc["created_at"]),
    )


class DatasetAnalysisService:
    """Uploads, extracts, validates, stores, queries, and bridges Excel/CSV datasets to campaigns."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database
        self.dataset_repo = UploadedDatasetRepository(database)
        self.recipient_repo = DatasetRecipientRepository(database)
        self.enrichment_repo = EnrichmentRecordRepository(database)
        self.campaign_repo = CampaignRepository(database)
        self.campaign_recipient_repo = CampaignRecipientRepository(database)
        self.suppression_repo = SuppressionRepository(database)
        self.account_repo = EmailAccountRepository(database)
        self.parser = SpreadsheetParserService()

    def _build_recipient_docs(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        dataset_id: str,
        raw_rows: list[dict[str, str]],
        mapping: DatasetColumnMapping,
    ) -> list[dict[str, Any]]:
        now = utc_now()
        seen_emails: set[str] = set()
        docs: list[dict[str, Any]] = []

        for idx, row in enumerate(raw_rows, start=1):
            structured: dict[str, str] = {}
            for k, v in row.items():
                key = sanitize_placeholder_key(k)
                structured[key] = "" if v is None else str(v).strip()

            raw_email = (row.get(mapping.email, "") if mapping.email else "").strip()
            name = (row.get(mapping.name, "") if mapping.name else "").strip() or None
            company = (row.get(mapping.company, "") if mapping.company else "").strip() or None
            designation = (row.get(mapping.designation, "") if mapping.designation else "").strip() or None
            industry = (row.get(mapping.industry, "") if mapping.industry else "").strip() or None
            location = (row.get(mapping.location, "") if mapping.location else "").strip() or None

            if name:
                structured["name"] = name
            if company:
                structured["company"] = company
            if designation:
                structured["designation"] = designation
            if industry:
                structured["industry"] = industry
            if location:
                structured["location"] = location

            if not raw_email:
                val_status = "missing_email"
                val_reason = "Email address is missing."
                norm_email = None
            else:
                ok, canonical, err = validate_recipient_email_syntax(raw_email)
                if not ok:
                    val_status = "invalid"
                    val_reason = err or "Invalid email format."
                    norm_email = raw_email.lower()
                elif canonical in seen_emails:
                    val_status = "duplicate"
                    val_reason = "Duplicate email address within dataset."
                    norm_email = canonical
                else:
                    seen_emails.add(canonical)
                    val_status = "valid"
                    val_reason = None
                    norm_email = canonical
                    structured["email"] = canonical

            docs.append(
                {
                    "_id": str(uuid4()),
                    "dataset_id": dataset_id,
                    "workspace_id": workspace_id,
                    "owner_user_id": owner_user_id,
                    "row_number": idx,
                    "email": norm_email,
                    "normalized_email": norm_email or "",
                    "raw_email": raw_email or None,
                    "name": name,
                    "company": company,
                    "designation": designation,
                    "industry": industry,
                    "location": location,
                    "structured_data": structured,
                    "validation_status": val_status,
                    "validation_reason": val_reason,
                    "created_at": now,
                }
            )
        return docs

    def upload_and_analyze(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        filename: str,
        content_type: str | None,
        content: bytes,
    ) -> UploadedDatasetItem:
        parsed = self.parser.parse_upload(
            filename=filename,
            content_type=content_type,
            content=content,
        )
        headers: list[str] = list(parsed["headers"] or [])
        mapping, uncertain = detect_extended_column_mapping(headers)
        selected_sheets: list[str] = list(parsed["selected_sheets"] or [])
        raw_rows: list[dict[str, str]] = list(parsed.get("rows") or [])

        dataset_id = str(uuid4())
        now = utc_now()
        recipient_docs = self._build_recipient_docs(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            dataset_id=dataset_id,
            raw_rows=raw_rows,
            mapping=mapping,
        )
        self.recipient_repo.replace_for_dataset(workspace_id, dataset_id, recipient_docs)
        stats = self.recipient_repo.compute_stats(workspace_id, dataset_id)

        dataset_doc = {
            "_id": dataset_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "filename": parsed["filename"],
            "file_type": parsed["file_format"],
            "sheet_names": parsed["sheet_names"],
            "selected_sheets": selected_sheets,
            "headers": headers,
            "raw_rows": raw_rows[:5000],
            "column_mapping": mapping.model_dump(),
            "mapping_uncertain": uncertain,
            "available_placeholders": parsed["available_placeholders"],
            "total_rows": stats["total_rows"],
            "valid_rows": stats["valid_rows"],
            "invalid_rows": stats["invalid_rows"],
            "processing_status": "needs_mapping" if uncertain else "ready",
            "created_at": now,
            "updated_at": now,
        }
        self.dataset_repo.create_dataset(dataset_doc)
        return _serialize_dataset(dataset_doc, stats)

    def apply_manual_mapping(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        dataset_id: str,
        payload: DatasetMappingUpdateRequest,
    ) -> UploadedDatasetItem:
        doc = self.dataset_repo.find_owned(workspace_id, owner_user_id, dataset_id)
        if doc is None:
            raise RagError("Dataset not found.", status_code=404, error_code="DATASET_NOT_FOUND")
        headers = set(doc.get("headers") or [])
        if payload.email_column not in headers:
            raise RagError(
                f"Email column '{payload.email_column}' not found in spreadsheet headers.",
                status_code=400,
                error_code="INVALID_COLUMN_MAPPING",
            )
        mapping = DatasetColumnMapping(
            email=payload.email_column,
            name=payload.name_column or None,
            company=payload.company_column or None,
            designation=payload.designation_column or None,
            industry=payload.industry_column or None,
            location=payload.location_column or None,
        )
        raw_rows = list(doc.get("raw_rows") or [])
        recipient_docs = self._build_recipient_docs(
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            dataset_id=dataset_id,
            raw_rows=raw_rows,
            mapping=mapping,
        )
        self.recipient_repo.replace_for_dataset(workspace_id, dataset_id, recipient_docs)
        stats = self.recipient_repo.compute_stats(workspace_id, dataset_id)
        updated = self.dataset_repo.update_dataset(
            workspace_id,
            owner_user_id,
            dataset_id,
            {
                "column_mapping": mapping.model_dump(),
                "mapping_uncertain": False,
                "processing_status": "ready",
                "total_rows": stats["total_rows"],
                "valid_rows": stats["valid_rows"],
                "invalid_rows": stats["invalid_rows"],
            },
        )
        return _serialize_dataset(updated or doc, stats)

    def list_datasets(self, workspace_id: str, owner_user_id: str) -> list[UploadedDatasetItem]:
        docs = self.dataset_repo.list_owned(workspace_id, owner_user_id)
        return [
            _serialize_dataset(d, self.recipient_repo.compute_stats(workspace_id, str(d["_id"])))
            for d in docs
        ]

    def get_dataset(self, workspace_id: str, owner_user_id: str, dataset_id: str) -> UploadedDatasetItem:
        doc = self.dataset_repo.find_owned(workspace_id, owner_user_id, dataset_id)
        if doc is None:
            raise RagError("Dataset not found.", status_code=404, error_code="DATASET_NOT_FOUND")
        stats = self.recipient_repo.compute_stats(workspace_id, dataset_id)
        return _serialize_dataset(doc, stats)

    def list_recipients(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        dataset_id: str,
        page: int = 1,
        limit: int = 20,
        industry: str | None = None,
        designation: str | None = None,
        location: str | None = None,
        company: str | None = None,
        validation_status: str = "all",
        search: str | None = None,
    ) -> DatasetRecipientPage:
        if self.dataset_repo.find_owned(workspace_id, owner_user_id, dataset_id) is None:
            raise RagError("Dataset not found.", status_code=404, error_code="DATASET_NOT_FOUND")
        docs, total, total_pages = self.recipient_repo.list_paginated(
            workspace_id,
            dataset_id=dataset_id,
            page=page,
            limit=limit,
            industry=industry,
            designation=designation,
            location=location,
            company=company,
            validation_status=validation_status,
            search=search,
        )
        return DatasetRecipientPage(
            items=[_serialize_recipient(d) for d in docs],
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
        )

    def run_structured_query(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        dataset_id: str,
        payload: DatasetQueryRequest,
    ) -> DatasetQueryResponseData:
        """Execute deterministic MongoDB query for exact counts, filters, and groupings."""
        if self.dataset_repo.find_owned(workspace_id, owner_user_id, dataset_id) is None:
            raise RagError("Dataset not found.", status_code=404, error_code="DATASET_NOT_FOUND")
        stats = self.recipient_repo.compute_stats(workspace_id, dataset_id)

        if payload.operation == "summary":
            return DatasetQueryResponseData(
                dataset_id=dataset_id,
                operation="summary",
                count=stats["total_rows"],
                summary=stats,
            )
        if payload.operation == "group_by_industry":
            return DatasetQueryResponseData(
                dataset_id=dataset_id,
                operation="group_by_industry",
                count=len(stats["industries"]),
                groups=stats["industries"],
            )
        if payload.operation == "group_by_location":
            return DatasetQueryResponseData(
                dataset_id=dataset_id,
                operation="group_by_location",
                count=len(stats["locations"]),
                groups=stats["locations"],
            )
        if payload.operation == "missing_emails":
            rows = self.recipient_repo.find_filtered(
                workspace_id,
                dataset_id=dataset_id,
                validation_status="missing_email",
                limit=payload.limit,
            )
            return DatasetQueryResponseData(
                dataset_id=dataset_id,
                operation="missing_emails",
                count=len(rows),
                recipients=[_serialize_recipient(r) for r in rows],
            )
        if payload.operation == "unique_companies":
            all_rows = self.recipient_repo.find_filtered(
                workspace_id, dataset_id=dataset_id, limit=5000
            )
            companies = sorted(
                {str(r["company"]).strip() for r in all_rows if r.get("company")}
            )
            return DatasetQueryResponseData(
                dataset_id=dataset_id,
                operation="unique_companies",
                count=len(companies),
                companies=companies,
            )

        rows = self.recipient_repo.find_filtered(
            workspace_id,
            dataset_id=dataset_id,
            industry=payload.industry,
            designation=payload.designation,
            location=payload.location,
            company=payload.company,
            validation_status=payload.validation_status,
            limit=payload.limit,
        )
        return DatasetQueryResponseData(
            dataset_id=dataset_id,
            operation="filter",
            count=len(rows),
            recipients=[_serialize_recipient(r) for r in rows],
        )

    def delete_dataset(self, workspace_id: str, owner_user_id: str, dataset_id: str) -> None:
        if not self.dataset_repo.delete_owned(workspace_id, owner_user_id, dataset_id):
            raise RagError("Dataset not found.", status_code=404, error_code="DATASET_NOT_FOUND")
        self.recipient_repo.delete_for_dataset(workspace_id, dataset_id)

    def create_campaign_draft_from_dataset(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        dataset_id: str,
        payload: DatasetCreateCampaignRequest,
    ) -> dict[str, Any]:
        """Bridge filtered dataset recipients + cached enrichments into a DRAFT Individual Campaign."""
        ds = self.dataset_repo.find_owned(workspace_id, owner_user_id, dataset_id)
        if ds is None:
            raise RagError("Dataset not found.", status_code=404, error_code="DATASET_NOT_FOUND")

        sender_acc = None
        if payload.sender_account_id:
            sender_acc = self.account_repo.find_account_with_credentials(
                workspace_id, payload.sender_account_id
            )
            if sender_acc is None or str(sender_acc.get("owner_user_id")) != owner_user_id:
                raise RagError(
                    "Selected sender email account does not belong to your workspace.",
                    status_code=403,
                    error_code="SENDER_ACCOUNT_FORBIDDEN",
                )

        rows = self.recipient_repo.find_filtered(
            workspace_id,
            dataset_id=dataset_id,
            industry=payload.industry,
            designation=payload.designation,
            location=payload.location,
            company=payload.company,
            validation_status="valid",
            limit=5000,
        )
        if not rows:
            raise RagError(
                "No valid recipients match the selected dataset filters.",
                status_code=400,
                error_code="NO_MATCHING_RECIPIENTS",
            )

        suppressed = self.suppression_repo.get_suppressed_set(workspace_id)
        now = utc_now()
        camp_id = str(uuid4())
        placeholders = list(ds.get("available_placeholders") or ["name", "email", "company", "designation"])
        if payload.include_enrichment_placeholders:
            for extra_key in ("company_summary", "company_website"):
                if extra_key not in placeholders:
                    placeholders.append(extra_key)

        body = (
            sanitize_html_content(payload.body_template)
            if payload.body_format == EmailBodyType.HTML
            else payload.body_template
        )
        recipient_docs: list[dict[str, Any]] = []
        valid_count = 0
        suppressed_count = 0
        for idx, row in enumerate(rows, start=1):
            email_addr = str(row.get("email") or "").strip().lower()
            is_sup = email_addr in suppressed
            if is_sup:
                suppressed_count += 1
            else:
                valid_count += 1

            rec_data = dict(row.get("structured_data") or {})
            if payload.include_enrichment_placeholders and row.get("company"):
                enr = self.enrichment_repo.find_by_company(workspace_id, str(row["company"]))
                if enr and enr.get("enriched_data"):
                    ed = dict(enr["enriched_data"])
                    if ed.get("description"):
                        rec_data["company_summary"] = str(ed["description"])
                    if ed.get("website"):
                        rec_data["company_website"] = str(ed["website"])

            recipient_docs.append(
                {
                    "_id": str(uuid4()),
                    "campaign_id": camp_id,
                    "workspace_id": workspace_id,
                    "owner_user_id": owner_user_id,
                    "row_number": idx,
                    "raw_email": email_addr,
                    "normalized_email": email_addr,
                    "name": row.get("name"),
                    "company": row.get("company"),
                    "designation": row.get("designation"),
                    "recipient_data": rec_data,
                    "validation_status": (
                        str(CampaignRecipientValidationStatus.SUPPRESSED)
                        if is_sup
                        else str(CampaignRecipientValidationStatus.VALID)
                    ),
                    "validation_reason": "Suppressed in workspace list." if is_sup else None,
                    "selected": not is_sup,
                    "status": (
                        str(CampaignRecipientStatus.SUPPRESSED)
                        if is_sup
                        else str(CampaignRecipientStatus.PENDING)
                    ),
                    "attempt_count": 0,
                    "provider_message_id": None,
                    "error_category": None,
                    "error_message": None,
                    "created_at": now,
                    "updated_at": now,
                }
            )

        campaign_doc = {
            "_id": camp_id,
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "campaign_name": payload.campaign_name.strip(),
            "sender_account_id": str(sender_acc["_id"]) if sender_acc else None,
            "sender_email": sender_acc.get("email_address") if sender_acc else None,
            "sender_provider": str(sender_acc["provider"]) if sender_acc else None,
            "subject_template": payload.subject_template.strip(),
            "body_template": body,
            "body_format": str(payload.body_format),
            "attachment_ids": [],
            "campaign_type": "marketing",
            "sending_mode": str(CampaignSendingMode.INDIVIDUAL),
            "unsubscribe_enabled": True,
            "permission_confirmed": False,
            "batch_size": 20,
            "rate_per_minute": 30,
            "status": str(CampaignStatus.VALIDATED if valid_count > 0 else CampaignStatus.DRAFT),
            "source_dataset_id": dataset_id,
            "source_dataset_filename": ds.get("filename"),
            "available_placeholders": placeholders,
            "total_recipients": len(recipient_docs),
            "valid_recipients": valid_count,
            "invalid_recipients": 0,
            "duplicate_recipients": 0,
            "missing_email_count": 0,
            "suppressed_count": suppressed_count,
            "selected_recipients": valid_count,
            "sent_count": 0,
            "failed_count": 0,
            "pending_count": valid_count,
            "bounced_count": 0,
            "skipped_count": suppressed_count,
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
        self.campaign_repo.create_campaign(campaign_doc)
        self.campaign_recipient_repo.insert_many_recipients(recipient_docs)
        return campaign_doc
