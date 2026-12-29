"""Workspace-verified email attachment validation and secure Cloudinary byte retrieval."""

from dataclasses import dataclass

from fastapi import status
import httpx
from pymongo.database import Database

from app.core.config import get_settings
from app.core.logging import logger
from app.models.enums import (
    CloudinaryDeliveryType,
    CloudinaryResourceType,
    EmailProvider,
)
from app.repositories.document_repository import DocumentRepository
from app.schemas.email_sending import EmailSendingError
from app.services.cloudinary_storage_service import (
    CloudinaryStorageError,
    CloudinaryStorageService,
)
from app.utils.file_validation import ALLOWED_EXTENSION_MIMES


@dataclass
class ResolvedAttachment:
    """Verified, in-memory attachment ready to embed into a provider email payload."""

    document_id: str
    filename: str
    mime_type: str
    size_bytes: int
    content: bytes


class AttachmentService:
    """Verifies workspace ownership, format/size rules, and fetches bytes from Cloudinary."""

    def __init__(
        self,
        database: Database | None = None,
        *,
        storage: CloudinaryStorageService | None = None,
    ) -> None:
        self.repo = DocumentRepository(database)
        self.storage = storage or CloudinaryStorageService()

    @staticmethod
    def _provider_max_bytes(provider: EmailProvider) -> int:
        settings = get_settings()
        global_max = settings.email_max_total_attachment_mb * 1024 * 1024
        provider_mb_map = {
            EmailProvider.GMAIL: settings.gmail_max_attachment_mb,
            EmailProvider.OUTLOOK: settings.outlook_max_attachment_mb,
            EmailProvider.SMTP: settings.smtp_max_attachment_mb,
        }
        provider_max = provider_mb_map[provider] * 1024 * 1024
        return min(global_max, provider_max)

    def _download_bytes_bounded(
        self,
        *,
        signed_url: str,
        max_bytes: int,
        filename: str,
    ) -> bytes:
        try:
            with httpx.Client(timeout=20.0) as client:
                with client.stream("GET", signed_url) as response:
                    if response.status_code == 404:
                        raise EmailSendingError(
                            f"Attachment '{filename}' could not be found in document storage.",
                            status_code=status.HTTP_404_NOT_FOUND,
                            error_code="ATTACHMENT_NOT_FOUND",
                        )
                    if response.status_code >= 400:
                        raise EmailSendingError(
                            f"Failed to retrieve attachment '{filename}' from storage.",
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            error_code="ATTACHMENT_RETRIEVAL_FAILED",
                        )
                    collected = bytearray()
                    for chunk in response.iter_bytes(65536):
                        collected.extend(chunk)
                        if len(collected) > max_bytes:
                            raise EmailSendingError(
                                f"Attachment '{filename}' exceeds the maximum allowed size.",
                                status_code=status.HTTP_400_BAD_REQUEST,
                                error_code="ATTACHMENT_TOO_LARGE",
                            )
                    return bytes(collected)
        except EmailSendingError:
            raise
        except httpx.TimeoutException as exc:
            raise EmailSendingError(
                f"Timed out retrieving attachment '{filename}' from storage.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                error_code="NETWORK_TIMEOUT",
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("HTTP error fetching attachment (%s).", type(exc).__name__)
            raise EmailSendingError(
                f"Unable to retrieve attachment '{filename}' from storage.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="ATTACHMENT_RETRIEVAL_FAILED",
            ) from exc

    def resolve_and_fetch_attachments(
        self,
        *,
        workspace_id: str,
        document_ids: list[str],
        provider: EmailProvider,
    ) -> list[ResolvedAttachment]:
        """Verify ownership, allowlist, and size limits, then stream bytes from Cloudinary."""
        if not document_ids:
            return []

        settings = get_settings()
        unique_ids = list(dict.fromkeys(doc_id.strip() for doc_id in document_ids if doc_id.strip()))
        if len(unique_ids) > settings.email_max_attachments:
            raise EmailSendingError(
                f"You can attach at most {settings.email_max_attachments} documents per email.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="TOO_MANY_ATTACHMENTS",
            )

        docs = self.repo.find_available_by_ids_in_workspace(workspace_id, unique_ids)
        by_id = {str(doc["_id"]): doc for doc in docs}
        missing = [doc_id for doc_id in unique_ids if doc_id not in by_id]
        if missing:
            raise EmailSendingError(
                "One or more attachments are unavailable or do not belong to your workspace.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="ATTACHMENT_ACCESS_DENIED",
            )

        max_total_bytes = self._provider_max_bytes(provider)
        max_total_mb = max_total_bytes // (1024 * 1024)
        total_declared_size = 0

        for doc_id in unique_ids:
            doc = by_id[doc_id]
            ext = str(doc.get("file_extension", "")).lower()
            if ext not in ALLOWED_EXTENSION_MIMES:
                raise EmailSendingError(
                    f"Unsupported attachment format '.{ext}'.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    error_code="UNSUPPORTED_ATTACHMENT",
                )
            total_declared_size += int(doc.get("file_size", 0))

        if total_declared_size > max_total_bytes:
            raise EmailSendingError(
                f"Total attachment size exceeds the {max_total_mb} MB limit for {provider.value}.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="ATTACHMENT_SIZE_LIMIT_EXCEEDED",
            )

        resolved: list[ResolvedAttachment] = []
        running_bytes = 0

        for doc_id in unique_ids:
            doc = by_id[doc_id]
            filename = str(doc["original_filename"])
            mime_type = str(doc.get("mime_type") or "application/octet-stream")
            try:
                signed_url, _ = self.storage.generate_signed_delivery_url(
                    public_id=str(doc["cloudinary_public_id"]),
                    file_extension=str(doc["file_extension"]).lower(),
                    resource_type=CloudinaryResourceType(doc["cloudinary_resource_type"]),
                    delivery_type=CloudinaryDeliveryType(doc["cloudinary_delivery_type"]),
                    attachment=True,
                )
            except CloudinaryStorageError as exc:
                raise EmailSendingError(
                    str(exc),
                    status_code=exc.status_code,
                    error_code="ATTACHMENT_RETRIEVAL_FAILED",
                ) from exc

            remaining_budget = max_total_bytes - running_bytes
            raw_bytes = self._download_bytes_bounded(
                signed_url=signed_url,
                max_bytes=remaining_budget,
                filename=filename,
            )
            running_bytes += len(raw_bytes)
            resolved.append(
                ResolvedAttachment(
                    document_id=doc_id,
                    filename=filename,
                    mime_type=mime_type,
                    size_bytes=len(raw_bytes),
                    content=raw_bytes,
                )
            )

        return resolved
