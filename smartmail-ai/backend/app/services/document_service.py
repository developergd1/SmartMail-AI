"""Business logic for workspace-isolated document upload, listing, preview, download, delete, and attachments."""

from collections.abc import Iterator
import tempfile
from typing import BinaryIO
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
import httpx
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.audit import log_security_event
from app.core.config import get_settings
from app.core.logging import logger
from app.models.document import build_document_record
from app.models.enums import (
    CloudinaryDeliveryType,
    CloudinaryResourceType,
    DocumentStatus,
    DocumentUploadStatus,
)
from app.repositories.document_repository import DocumentRepository
from app.repositories.email_account_repository import record_workspace_activity
from app.schemas.documents import (
    AttachmentValidationResponse,
    DocumentBatchItemResult,
    DocumentBatchUploadResponse,
    DocumentConfigResponse,
    DocumentDownloadData,
    DocumentListPagination,
    DocumentPreviewData,
    DocumentResponse,
    DocumentUploadCompleteRequest,
    DocumentUploadInitiateRequest,
    DocumentUploadInitiateResponse,
    SignedUploadParameters,
    ValidatedAttachmentItem,
)
from app.services.cloudinary_storage_service import (
    CloudinaryStorageError,
    CloudinaryStorageService,
    build_public_id,
)
from app.services.document_validation_service import DocumentValidationService
from app.utils.datetime import ensure_utc, utc_now
from app.utils.file_validation import (
    ALLOWED_EXTENSION_MIMES,
    FileValidationError,
    inspect_file_signature,
)

_PREVIEWABLE_IMAGE_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "webp"})
_MAX_TEXT_PREVIEW_BYTES = 256 * 1024
_UPLOAD_CHUNK_BYTES = 64 * 1024


def is_preview_supported(doc: dict) -> bool:
    """Return True when the document format & resource_type support secure inline preview."""
    ext = str(doc.get("file_extension") or "").lower()
    resource_type = str(doc.get("cloudinary_resource_type") or "")
    if ext in _PREVIEWABLE_IMAGE_EXTENSIONS or ext == "txt":
        return True
    if ext == "pdf" and resource_type == str(CloudinaryResourceType.IMAGE):
        return True
    return False


def serialize_document(doc: dict) -> DocumentResponse:
    """Serialize safe MongoDB document metadata without ever returning secrets or permanent URLs."""
    return DocumentResponse(
        id=str(doc["_id"]),
        workspace_id=str(doc["workspace_id"]),
        owner_user_id=str(doc["owner_user_id"]),
        original_filename=str(doc["original_filename"]),
        file_extension=str(doc["file_extension"]),
        mime_type=str(doc["mime_type"]),
        file_size=int(doc["file_size"]),
        storage_provider=str(doc.get("storage_provider") or "cloudinary"),
        cloudinary_asset_id=doc.get("cloudinary_asset_id"),
        cloudinary_public_id=str(doc["cloudinary_public_id"]),
        cloudinary_resource_type=CloudinaryResourceType(doc["cloudinary_resource_type"]),
        cloudinary_delivery_type=CloudinaryDeliveryType(doc["cloudinary_delivery_type"]),
        document_status=DocumentStatus(doc["document_status"]),
        upload_status=DocumentUploadStatus(doc["upload_status"]),
        is_deleted=bool(doc.get("is_deleted", False)),
        preview_supported=is_preview_supported(doc),
        created_at=ensure_utc(doc["created_at"]),
        updated_at=ensure_utc(doc["updated_at"]),
        deleted_at=ensure_utc(doc["deleted_at"]) if doc.get("deleted_at") else None,
    )


class DocumentService:
    """Coordinates document validation, Cloudinary private storage, and MongoDB metadata."""

    def __init__(self, database: Database | None = None) -> None:
        self.repo = DocumentRepository(database)
        self.validator = DocumentValidationService()
        self.storage = CloudinaryStorageService()

    def get_config(self) -> DocumentConfigResponse:
        settings = get_settings()
        return DocumentConfigResponse(
            cloudinary_configured=settings.is_cloudinary_configured,
            max_file_size_mb=settings.max_file_size_mb,
            max_files_per_upload=settings.max_files_per_upload,
            url_expiry_seconds=settings.document_url_expiry_seconds,
            allowed_extensions=sorted(ALLOWED_EXTENSION_MIMES.keys()),
        )

    def initiate_upload(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        payload: DocumentUploadInitiateRequest,
        client_ip: str | None = None,
    ) -> DocumentUploadInitiateResponse:
        header_bytes = self.validator.decode_optional_header(payload.file_header_base64)
        descriptor = self.validator.validate_initiation(
            raw_filename=payload.original_filename,
            file_size=payload.file_size,
            declared_mime=payload.mime_type,
            header_bytes=header_bytes,
        )

        document_id = str(uuid4())
        public_id = build_public_id(
            workspace_id=workspace_id,
            document_id=document_id,
            file_extension=descriptor.file_extension,
            resource_type=descriptor.resource_type,
        )

        try:
            signed_params = self.storage.create_signed_upload_params(
                public_id=public_id,
                resource_type=descriptor.resource_type,
            )
        except HTTPException:
            raise
        except CloudinaryStorageError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

        now = utc_now()
        record = build_document_record(
            document_id=document_id,
            workspace_id=workspace_id,
            owner_user_id=owner_user_id,
            original_filename=descriptor.original_filename,
            file_extension=descriptor.file_extension,
            mime_type=descriptor.canonical_mime_type,
            file_size=payload.file_size,
            cloudinary_public_id=public_id,
            cloudinary_resource_type=descriptor.resource_type,
            cloudinary_delivery_type=CloudinaryDeliveryType.AUTHENTICATED,
            document_status=DocumentStatus.PENDING_UPLOAD,
            upload_status=DocumentUploadStatus.INITIATED,
            now=now,
        )
        self.repo.create_document(record)

        log_security_event(
            "document.upload_initiated",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=document_id,
            ip=client_ip,
        )

        return DocumentUploadInitiateResponse(
            success=True,
            document_id=document_id,
            original_filename=descriptor.original_filename,
            file_extension=descriptor.file_extension,
            mime_type=descriptor.canonical_mime_type,
            upload_params=SignedUploadParameters(**signed_params),
        )

    def complete_upload(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        payload: DocumentUploadCompleteRequest,
        client_ip: str | None = None,
    ) -> DocumentResponse:
        doc = self.repo.find_by_id_in_workspace(workspace_id, payload.document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document upload session not found.",
            )

        current_status = DocumentStatus(doc["document_status"])
        if current_status == DocumentStatus.AVAILABLE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This document upload has already been finalized.",
            )
        if current_status not in {DocumentStatus.PENDING_UPLOAD, DocumentStatus.UPLOADING}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Upload session is no longer active.",
            )

        expected_public_id = str(doc["cloudinary_public_id"])
        if payload.cloudinary_public_id != expected_public_id:
            self._reject_document(
                workspace_id=workspace_id,
                document_id=payload.document_id,
                reason="Public ID mismatch during completion.",
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cloudinary public_id does not match the initiated upload.",
            )

        expected_resource_type = CloudinaryResourceType(doc["cloudinary_resource_type"])
        try:
            verified_asset = self.storage.verify_uploaded_asset(
                expected_public_id=expected_public_id,
                expected_resource_type=expected_resource_type,
                version=payload.version,
                signature=payload.signature,
            )
            self.validator.validate_size(verified_asset.bytes)

            # Verify stored asset header bytes to catch spoofed direct uploads.
            header_sample = self.storage.fetch_asset_header(
                public_id=expected_public_id,
                file_extension=str(doc["file_extension"]),
                resource_type=verified_asset.resource_type,
            )
            inspect_file_signature(
                extension=str(doc["file_extension"]),
                header_bytes=header_sample,
            )
        except (CloudinaryStorageError, FileValidationError, HTTPException) as exc:
            error_msg = exc.detail if isinstance(exc, HTTPException) else str(exc)
            # Clean up untrusted or policy-violating asset from Cloudinary best-effort.
            try:
                self.storage.delete_asset(
                    public_id=expected_public_id,
                    resource_type=expected_resource_type,
                    delivery_type=CloudinaryDeliveryType.AUTHENTICATED,
                )
            except Exception:
                pass
            self._reject_document(
                workspace_id=workspace_id,
                document_id=payload.document_id,
                reason=str(error_msg),
            )
            if isinstance(exc, HTTPException):
                raise
            status_code = (
                exc.status_code
                if isinstance(exc, CloudinaryStorageError)
                else status.HTTP_400_BAD_REQUEST
            )
            raise HTTPException(status_code=status_code, detail=str(error_msg)) from exc

        updated = self.repo.mark_available(
            workspace_id=workspace_id,
            document_id=payload.document_id,
            cloudinary_asset_id=verified_asset.asset_id,
            cloudinary_public_id=verified_asset.public_id,
            cloudinary_resource_type=verified_asset.resource_type,
            cloudinary_delivery_type=verified_asset.delivery_type,
            file_size=verified_asset.bytes,
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to finalize document metadata.",
            )

        self._record_document_activity(
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            activity_type="document_uploaded",
            description=f"Uploaded document '{updated['original_filename']}'",
        )
        log_security_event(
            "document.uploaded",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=payload.document_id,
            ip=client_ip,
        )
        return serialize_document(updated)

    def _reject_document(self, *, workspace_id: str, document_id: str, reason: str) -> None:
        self.repo.mark_status(
            workspace_id=workspace_id,
            document_id=document_id,
            document_status=DocumentStatus.REJECTED,
            upload_status=DocumentUploadStatus.REJECTED,
            error_message=reason[:300],
        )

    def _read_bounded_upload(self, upload_file: UploadFile) -> tuple[BinaryIO, bytes]:
        """Stream an UploadFile into a SpooledTemporaryFile while enforcing max_file_size_bytes."""
        settings = get_settings()
        max_bytes = settings.max_file_size_bytes
        spool: BinaryIO = tempfile.SpooledTemporaryFile(max_size=1024 * 1024)
        total = 0

        try:
            upload_file.file.seek(0)
        except Exception:
            pass

        while True:
            chunk = upload_file.file.read(_UPLOAD_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                spool.close()
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"File exceeds the maximum allowed size of {settings.max_file_size_mb} MB.",
                )
            spool.write(chunk)

        if total == 0:
            spool.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file cannot be empty.",
            )

        spool.seek(0)
        content_bytes = spool.read()
        spool.seek(0)
        return spool, content_bytes

    def upload_single_file(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        upload_file: UploadFile,
        client_ip: str | None = None,
    ) -> DocumentResponse:
        spool, content_bytes = self._read_bounded_upload(upload_file)
        try:
            descriptor = self.validator.validate_full_file(
                raw_filename=upload_file.filename or "",
                declared_mime=upload_file.content_type,
                content=content_bytes,
            )

            document_id = str(uuid4())
            public_id = build_public_id(
                workspace_id=workspace_id,
                document_id=document_id,
                file_extension=descriptor.file_extension,
                resource_type=descriptor.resource_type,
            )

            spool.seek(0)
            try:
                uploaded = self.storage.upload_file(
                    spool,
                    public_id=public_id,
                    resource_type=descriptor.resource_type,
                )
            except CloudinaryStorageError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

            now = utc_now()
            record = build_document_record(
                document_id=document_id,
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                original_filename=descriptor.original_filename,
                file_extension=descriptor.file_extension,
                mime_type=descriptor.canonical_mime_type,
                file_size=uploaded.bytes or len(content_bytes),
                cloudinary_asset_id=uploaded.asset_id,
                cloudinary_public_id=uploaded.public_id,
                cloudinary_resource_type=uploaded.resource_type,
                cloudinary_delivery_type=uploaded.delivery_type,
                document_status=DocumentStatus.AVAILABLE,
                upload_status=DocumentUploadStatus.COMPLETED,
                now=now,
            )
            try:
                self.repo.create_document(record)
            except PyMongoError as exc:
                logger.error("MongoDB insert failed after Cloudinary upload (%s); rolling back asset.", type(exc).__name__)
                try:
                    self.storage.delete_asset(
                        public_id=uploaded.public_id,
                        resource_type=uploaded.resource_type,
                        delivery_type=uploaded.delivery_type,
                    )
                except Exception:
                    logger.warning("Cleanup delete after MongoDB failure did not complete for doc %s.", document_id)
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Unable to save document metadata. Please retry upload.",
                ) from exc

            self._record_document_activity(
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                activity_type="document_uploaded",
                description=f"Uploaded document '{descriptor.original_filename}'",
            )
            log_security_event(
                "document.uploaded",
                workspace_id=workspace_id,
                actor_user_id=owner_user_id,
                target_id=document_id,
                ip=client_ip,
            )
            return serialize_document(record)
        finally:
            spool.close()

    def upload_multiple_files(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        files: list[UploadFile],
        client_ip: str | None = None,
    ) -> DocumentBatchUploadResponse:
        settings = get_settings()
        if not files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one file is required.",
            )
        if len(files) > settings.max_files_per_upload:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"You can upload at most {settings.max_files_per_upload} files per batch.",
            )

        results: list[DocumentBatchItemResult] = []
        uploaded_count = 0
        failed_count = 0

        for file_item in files:
            display_name = file_item.filename or "unnamed"
            try:
                doc = self.upload_single_file(
                    workspace_id=workspace_id,
                    owner_user_id=owner_user_id,
                    upload_file=file_item,
                    client_ip=client_ip,
                )
                uploaded_count += 1
                results.append(
                    DocumentBatchItemResult(
                        filename=doc.original_filename,
                        success=True,
                        document=doc,
                    )
                )
            except HTTPException as exc:
                failed_count += 1
                results.append(
                    DocumentBatchItemResult(
                        filename=display_name,
                        success=False,
                        error=str(exc.detail),
                    )
                )

        return DocumentBatchUploadResponse(
            success=uploaded_count > 0 and failed_count == 0,
            total_files=len(files),
            uploaded_count=uploaded_count,
            failed_count=failed_count,
            results=results,
        )

    def list_documents(
        self,
        *,
        workspace_id: str,
        page: int = 1,
        limit: int = 10,
        search: str | None = None,
        file_type: str | None = None,
        status_filter: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> DocumentListPagination:
        records, total, total_pages = self.repo.list_documents(
            workspace_id,
            page=page,
            limit=limit,
            search=search,
            file_type=file_type,
            status_filter=status_filter,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return DocumentListPagination(
            items=[serialize_document(item) for item in records],
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
        )

    def _require_accessible_document(
        self,
        *,
        workspace_id: str,
        document_id: str,
    ) -> dict:
        doc = self.repo.find_by_id_in_workspace(workspace_id, document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        if doc.get("document_status") != str(DocumentStatus.AVAILABLE) or doc.get("is_deleted"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Document is not currently available for access.",
            )
        return doc

    def get_document(self, *, workspace_id: str, document_id: str) -> DocumentResponse:
        doc = self.repo.find_by_id_in_workspace(workspace_id, document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return serialize_document(doc)

    def get_preview(
        self,
        *,
        workspace_id: str,
        document_id: str,
    ) -> DocumentPreviewData:
        doc = self._require_accessible_document(
            workspace_id=workspace_id,
            document_id=document_id,
        )
        ext = str(doc["file_extension"]).lower()
        resource_type = CloudinaryResourceType(doc["cloudinary_resource_type"])
        delivery_type = CloudinaryDeliveryType(doc["cloudinary_delivery_type"])

        if not is_preview_supported(doc):
            reason = (
                "Password-protected PDFs use raw storage and must be downloaded to view."
                if ext == "pdf" and resource_type == CloudinaryResourceType.RAW
                else f"Inline preview is not supported for .{ext} files. Please download the document."
            )
            return DocumentPreviewData(
                document_id=document_id,
                original_filename=str(doc["original_filename"]),
                file_extension=ext,
                mime_type=str(doc["mime_type"]),
                preview_supported=False,
                preview_kind="unsupported",
                message=reason,
            )

        try:
            signed_url, expires_at = self.storage.generate_signed_delivery_url(
                public_id=str(doc["cloudinary_public_id"]),
                file_extension=ext,
                resource_type=resource_type,
                delivery_type=delivery_type,
                attachment=False,
            )
        except CloudinaryStorageError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

        if ext == "txt":
            text_content = self._fetch_text_preview(signed_url)
            return DocumentPreviewData(
                document_id=document_id,
                original_filename=str(doc["original_filename"]),
                file_extension=ext,
                mime_type=str(doc["mime_type"]),
                preview_supported=True,
                preview_kind="text",
                signed_url=signed_url,
                expires_at=expires_at,
                text_content=text_content,
            )

        kind = "pdf" if ext == "pdf" else "image"
        return DocumentPreviewData(
            document_id=document_id,
            original_filename=str(doc["original_filename"]),
            file_extension=ext,
            mime_type=str(doc["mime_type"]),
            preview_supported=True,
            preview_kind=kind,
            signed_url=signed_url,
            expires_at=expires_at,
        )

    def _fetch_text_preview(self, signed_url: str) -> str | None:
        try:
            with httpx.Client(timeout=10.0) as client:
                with client.stream(
                    "GET",
                    signed_url,
                    headers={"Range": f"bytes=0-{_MAX_TEXT_PREVIEW_BYTES - 1}"},
                ) as response:
                    if response.status_code == 404:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail="Document asset is missing from storage.",
                        )
                    if response.status_code not in (200, 206):
                        raise HTTPException(
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            detail="Unable to retrieve document preview from storage.",
                        )
                    buf = bytearray()
                    for chunk in response.iter_bytes(8192):
                        buf.extend(chunk)
                        if len(buf) >= _MAX_TEXT_PREVIEW_BYTES:
                            break
                    text = bytes(buf[:_MAX_TEXT_PREVIEW_BYTES]).decode("utf-8", errors="replace")
                    if len(buf) >= _MAX_TEXT_PREVIEW_BYTES:
                        text += "\n\n[Preview truncated — download file to inspect full text.]"
                    return text
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Failed to load TXT preview (%s).", type(exc).__name__)
            return None

    def get_download(
        self,
        *,
        workspace_id: str,
        document_id: str,
    ) -> DocumentDownloadData:
        doc = self._require_accessible_document(
            workspace_id=workspace_id,
            document_id=document_id,
        )
        try:
            download_url, expires_at = self.storage.generate_signed_delivery_url(
                public_id=str(doc["cloudinary_public_id"]),
                file_extension=str(doc["file_extension"]).lower(),
                resource_type=CloudinaryResourceType(doc["cloudinary_resource_type"]),
                delivery_type=CloudinaryDeliveryType(doc["cloudinary_delivery_type"]),
                attachment=True,
            )
        except CloudinaryStorageError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

        settings = get_settings()
        return DocumentDownloadData(
            document_id=document_id,
            original_filename=str(doc["original_filename"]),
            mime_type=str(doc["mime_type"]),
            download_url=download_url,
            stream_path=f"{settings.api_v1_prefix}/documents/{document_id}/download?stream=true",
            expires_at=expires_at,
        )

    def stream_download(
        self,
        *,
        workspace_id: str,
        document_id: str,
        inline: bool = False,
    ) -> StreamingResponse:
        doc = self._require_accessible_document(
            workspace_id=workspace_id,
            document_id=document_id,
        )
        try:
            signed_url, _ = self.storage.generate_signed_delivery_url(
                public_id=str(doc["cloudinary_public_id"]),
                file_extension=str(doc["file_extension"]).lower(),
                resource_type=CloudinaryResourceType(doc["cloudinary_resource_type"]),
                delivery_type=CloudinaryDeliveryType(doc["cloudinary_delivery_type"]),
                attachment=not inline,
            )
        except CloudinaryStorageError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

        try:
            client = httpx.Client(timeout=30.0)
            req = client.build_request("GET", signed_url)
            upstream = client.send(req, stream=True)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to stream document from storage.",
            ) from exc

        if upstream.status_code == 404:
            upstream.close()
            client.close()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document asset is missing from storage.",
            )
        if upstream.status_code >= 400:
            upstream.close()
            client.close()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Storage provider rejected document download request.",
            )

        def iter_stream() -> Iterator[bytes]:
            try:
                for chunk in upstream.iter_bytes(65536):
                    yield chunk
            finally:
                upstream.close()
                client.close()

        safe_filename = str(doc["original_filename"]).replace('"', "_")
        disposition = "inline" if inline else "attachment"
        return StreamingResponse(
            iter_stream(),
            media_type=str(doc["mime_type"]),
            headers={
                "Content-Disposition": f'{disposition}; filename="{safe_filename}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
        )

    def delete_document(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        document_id: str,
        client_ip: str | None = None,
    ) -> DocumentResponse:
        doc = self.repo.find_by_id_in_workspace(workspace_id, document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )

        # Mark deletion_pending first so preview/download/attachments reject immediately.
        if doc.get("document_status") != str(DocumentStatus.DELETION_PENDING):
            self.repo.mark_status(
                workspace_id=workspace_id,
                document_id=document_id,
                document_status=DocumentStatus.DELETION_PENDING,
            )

        # Delete remote Cloudinary asset only using trusted MongoDB identifiers.
        try:
            if doc.get("cloudinary_asset_id") or doc.get("document_status") != str(DocumentStatus.PENDING_UPLOAD):
                self.storage.delete_asset(
                    public_id=str(doc["cloudinary_public_id"]),
                    resource_type=CloudinaryResourceType(doc["cloudinary_resource_type"]),
                    delivery_type=CloudinaryDeliveryType(doc["cloudinary_delivery_type"]),
                )
        except CloudinaryStorageError as exc:
            self.repo.mark_status(
                workspace_id=workspace_id,
                document_id=document_id,
                document_status=DocumentStatus.DELETION_PENDING,
                error_message=str(exc)[:300],
            )
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

        try:
            deleted = self.repo.mark_soft_deleted(
                workspace_id=workspace_id,
                document_id=document_id,
            )
        except PyMongoError as exc:
            logger.error("MongoDB soft-delete update failed (%s).", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Cloudinary asset deleted, but metadata update failed. Please retry.",
            ) from exc

        if deleted is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )

        # Remove any associated RAG vector chunks for this deleted document.
        try:
            from app.services.vector_store_service import VectorStoreService

            VectorStoreService(self.repo.db).delete_document_vectors(
                workspace_id, document_id
            )
        except Exception:
            logger.warning("Failed to remove RAG vectors for deleted document %s.", document_id)

        self._record_document_activity(
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            activity_type="document_deleted",
            description=f"Deleted document '{deleted['original_filename']}'",
        )
        log_security_event(
            "document.deleted",
            workspace_id=workspace_id,
            actor_user_id=owner_user_id,
            target_id=document_id,
            ip=client_ip,
        )
        return serialize_document(deleted)

    def validate_attachments(
        self,
        *,
        workspace_id: str,
        document_ids: list[str],
    ) -> AttachmentValidationResponse:
        # Deduplicate preserving request order.
        unique_ids = list(dict.fromkeys(doc_id.strip() for doc_id in document_ids if doc_id.strip()))
        if not unique_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one valid document_id is required.",
            )

        docs = self.repo.find_available_by_ids_in_workspace(workspace_id, unique_ids)
        by_id = {str(doc["_id"]): doc for doc in docs}
        missing_or_invalid = [doc_id for doc_id in unique_ids if doc_id not in by_id]
        if missing_or_invalid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="One or more selected documents are unavailable or do not belong to your workspace.",
            )

        attachments = [
            ValidatedAttachmentItem(
                document_id=str(by_id[doc_id]["_id"]),
                original_filename=str(by_id[doc_id]["original_filename"]),
                file_extension=str(by_id[doc_id]["file_extension"]),
                mime_type=str(by_id[doc_id]["mime_type"]),
                file_size=int(by_id[doc_id]["file_size"]),
                document_status=DocumentStatus(by_id[doc_id]["document_status"]),
            )
            for doc_id in unique_ids
        ]
        return AttachmentValidationResponse(success=True, attachments=attachments)

    def _record_document_activity(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        activity_type: str,
        description: str,
    ) -> None:
        _ = actor_user_id
        try:
            record_workspace_activity(
                self.repo.db,
                workspace_id=workspace_id,
                activity_type=activity_type,
                description=description,
            )
        except Exception as exc:
            logger.warning("Unable to record document activity (%s).", type(exc).__name__)
