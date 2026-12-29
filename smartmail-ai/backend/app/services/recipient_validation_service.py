"""Recipient extraction, syntax/duplicate/suppression cleaning, and validation service."""

import re
from typing import Any
from uuid import uuid4

from email_validator import EmailNotValidError, validate_email

from app.models.enums import (
    CampaignRecipientStatus,
    CampaignRecipientValidationStatus,
    DeliveryStatus,
)
from app.services.spreadsheet_parser_service import sanitize_placeholder_key
from app.utils.datetime import utc_now

_WHITESPACE_RE = re.compile(r"\s+")
_CONTROL_RE = re.compile(r"[\r\n\x00-\x1f\x7f]")


def _clean_cell(val: Any, *, max_len: int = 320) -> str:
    if val is None:
        return ""
    text = _CONTROL_RE.sub(" ", str(val)).strip()
    return _WHITESPACE_RE.sub(" ", text)[:max_len]


def validate_recipient_email_syntax(raw_email: str) -> tuple[bool, str, str | None]:
    """Validate and normalize email format without making inbox/DNS claims."""
    trimmed = raw_email.strip()
    if not trimmed:
        return False, "", "Email address is missing."
    if any(ch in trimmed for ch in ("\r", "\n", "\x00")):
        return False, "", "Email address contains invalid control characters."
    try:
        parsed = validate_email(trimmed, check_deliverability=False)
        return True, parsed.normalized.lower(), None
    except EmailNotValidError:
        return False, trimmed.lower(), "Invalid email address syntax."


class RecipientValidationService:
    """Normalizes mapped rows and classifies Valid / Invalid / Duplicate / Missing / Suppressed."""

    def build_recipient_documents(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        campaign_id: str,
        rows: list[dict[str, str]],
        email_column: str,
        name_column: str | None = None,
        company_column: str | None = None,
        designation_column: str | None = None,
        custom_columns: dict[str, str] | None = None,
        suppressed_emails: set[str] | None = None,
        exclude_duplicates: bool = True,
        start_row_number: int = 1,
    ) -> tuple[list[dict[str, Any]], dict[str, int]]:
        suppressed = suppressed_emails or set()
        seen_emails: set[str] = set()
        now = utc_now()

        docs: list[dict[str, Any]] = []
        summary = {
            "total_rows": 0,
            "valid_emails": 0,
            "invalid_emails": 0,
            "duplicate_emails": 0,
            "missing_email": 0,
            "suppressed_emails": 0,
        }

        for offset, row in enumerate(rows):
            summary["total_rows"] += 1
            raw_email = (row.get(email_column) or "").strip()
            name = _clean_cell(row.get(name_column or ""), max_len=150) if name_column else ""
            company = _clean_cell(row.get(company_column or ""), max_len=150) if company_column else ""
            designation = (
                _clean_cell(row.get(designation_column or ""), max_len=150)
                if designation_column
                else ""
            )

            recipient_data: dict[str, str] = {}
            for col_name, col_val in row.items():
                key = (custom_columns or {}).get(col_name) or sanitize_placeholder_key(col_name)
                recipient_data[key] = _clean_cell(col_val, max_len=500)

            recipient_data["name"] = name
            recipient_data["email"] = raw_email
            recipient_data["company"] = company
            recipient_data["designation"] = designation

            if not raw_email:
                val_status = CampaignRecipientValidationStatus.MISSING_EMAIL
                val_reason = "Email address is missing."
                normalized = ""
                summary["missing_email"] += 1
                selected = False
                exec_status = CampaignRecipientStatus.SKIPPED
            else:
                ok, normalized, err = validate_recipient_email_syntax(raw_email)
                if not ok:
                    val_status = CampaignRecipientValidationStatus.INVALID
                    val_reason = err or "Invalid email syntax."
                    summary["invalid_emails"] += 1
                    selected = False
                    exec_status = CampaignRecipientStatus.SKIPPED
                elif normalized in suppressed:
                    val_status = CampaignRecipientValidationStatus.SUPPRESSED
                    val_reason = "Recipient is on the workspace suppression / unsubscribe list."
                    summary["suppressed_emails"] += 1
                    selected = False
                    exec_status = CampaignRecipientStatus.SUPPRESSED
                elif normalized in seen_emails and exclude_duplicates:
                    val_status = CampaignRecipientValidationStatus.DUPLICATE
                    val_reason = "Duplicate email address within import list."
                    summary["duplicate_emails"] += 1
                    selected = False
                    exec_status = CampaignRecipientStatus.SKIPPED
                else:
                    seen_emails.add(normalized)
                    recipient_data["email"] = normalized
                    val_status = CampaignRecipientValidationStatus.VALID
                    val_reason = None
                    summary["valid_emails"] += 1
                    selected = True
                    exec_status = CampaignRecipientStatus.PENDING

            docs.append(
                {
                    "_id": str(uuid4()),
                    "campaign_id": campaign_id,
                    "workspace_id": workspace_id,
                    "owner_user_id": owner_user_id,
                    "row_number": start_row_number + offset,
                    "raw_email": raw_email or None,
                    "normalized_email": normalized,
                    "name": name or None,
                    "company": company or None,
                    "designation": designation or None,
                    "recipient_data": recipient_data,
                    "validation_status": str(val_status),
                    "validation_reason": val_reason,
                    "selected": selected,
                    "status": str(exec_status),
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

        return docs, summary
