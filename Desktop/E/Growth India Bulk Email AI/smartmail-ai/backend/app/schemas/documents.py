"""Pydantic request and response schemas for Phase 5 Document Management."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    CloudinaryDeliveryType,
    CloudinaryResourceType,
    DocumentStatus,
    DocumentUploadStatus,
)


class DocumentConfigResponse(BaseModel):
    """Non-secret upload configuration exposed to authenticated frontend."""

    cloudinary_configured: bool
    max_file_size_mb: int
    max_files_per_upload: int
    url_expiry_seconds: int
    allowed_extensions: list[str]


class DocumentUploadInitiateRequest(BaseModel):
    """Metadata sent before direct Cloudinary upload to receive signed upload parameters."""

    original_filename: str = Field(..., min_length=1, max_length=255)
    file_size: int = Field(..., ge=1)
    mime_type: str | None = Field(default=None, max_length=200)
    file_header_base64: str | None = Field(default=None, max_length=65536)


class SignedUploadParameters(BaseModel):
    """Short-lived signed parameters for direct browser-to-Cloudinary authenticated upload."""

    upload_url: str
    cloud_name: str
    api_key: str
    timestamp: int
    signature: str
    public_id: str
    resource_type: CloudinaryResourceType
    delivery_type: CloudinaryDeliveryType
    overwrite: bool = False
    unique_filename: bool = False


class DocumentUploadInitiateResponse(BaseModel):
    """Server-created pending document ID and signed Cloudinary upload params."""

    success: bool = True
    document_id: str
    original_filename: str
    file_extension: str
    mime_type: str
    upload_params: SignedUploadParameters


class DocumentUploadCompleteRequest(BaseModel):
    """Upload completion payload returned by client after direct Cloudinary upload."""

    document_id: str = Field(..., min_length=1, max_length=128)
    cloudinary_public_id: str = Field(..., min_length=1, max_length=300)
    cloudinary_asset_id: str | None = Field(default=None, max_length=128)
    version: int = Field(..., ge=1)
    signature: str = Field(..., min_length=1, max_length=256)
    resource_type: CloudinaryResourceType | None = None


class DocumentResponse(BaseModel):
    """Safe workspace document metadata returned by APIs (no secrets or permanent URLs)."""

    id: str
    workspace_id: str
    owner_user_id: str
    original_filename: str
    file_extension: str
    mime_type: str
    file_size: int
    storage_provider: str = "cloudinary"
    cloudinary_asset_id: str | None = None
    cloudinary_public_id: str
    cloudinary_resource_type: CloudinaryResourceType
    cloudinary_delivery_type: CloudinaryDeliveryType
    document_status: DocumentStatus
    upload_status: DocumentUploadStatus
    is_deleted: bool = False
    preview_supported: bool = False
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None


class DocumentActionResponse(BaseModel):
    """Single-document action response envelope."""

    success: bool = True
    message: str
    data: DocumentResponse


class DocumentBatchItemResult(BaseModel):
    """Per-file outcome when uploading multiple documents in one request."""

    filename: str
    success: bool
    document: DocumentResponse | None = None
    error: str | None = None


class DocumentBatchUploadResponse(BaseModel):
    """Structured multi-file upload report supporting partial success."""

    success: bool
    total_files: int
    uploaded_count: int
    failed_count: int
    results: list[DocumentBatchItemResult]


class DocumentListPagination(BaseModel):
    """Paginated listing data envelope."""

    items: list[DocumentResponse] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    limit: int = 10
    total_pages: int = 1


class DocumentListResponse(BaseModel):
    """Workspace-scoped document listing response."""

    success: bool = True
    data: DocumentListPagination


class DocumentPreviewData(BaseModel):
    """Signed short-lived preview payload or explicit unsupported-format indicator."""

    document_id: str
    original_filename: str
    file_extension: str
    mime_type: str
    preview_supported: bool
    preview_kind: Literal["image", "pdf", "text", "unsupported"]
    signed_url: str | None = None
    expires_at: int | None = None
    text_content: str | None = None
    message: str | None = None


class DocumentPreviewResponse(BaseModel):
    success: bool = True
    data: DocumentPreviewData


class DocumentDownloadData(BaseModel):
    """Short-lived signed download URL and sanitized original filename."""

    document_id: str
    original_filename: str
    mime_type: str
    download_url: str
    stream_path: str
    expires_at: int


class DocumentDownloadResponse(BaseModel):
    success: bool = True
    data: DocumentDownloadData


class AttachmentValidationRequest(BaseModel):
    """List of workspace document IDs selected as email attachments."""

    document_ids: list[str] = Field(..., min_length=1, max_length=25)


class ValidatedAttachmentItem(BaseModel):
    """Server-verified attachment metadata safe for Compose Email state."""

    document_id: str
    original_filename: str
    file_extension: str
    mime_type: str
    file_size: int
    document_status: DocumentStatus


class AttachmentValidationResponse(BaseModel):
    """Validated attachments confirmed to belong to the authenticated workspace."""

    success: bool = True
    attachments: list[ValidatedAttachmentItem]
