"""MongoDB document metadata builder for workspace-scoped files."""

from datetime import datetime
from typing import Any

from app.models.enums import (
    CloudinaryDeliveryType,
    CloudinaryResourceType,
    DocumentStatus,
    DocumentUploadStatus,
)


def build_document_record(
    *,
    document_id: str,
    workspace_id: str,
    owner_user_id: str,
    original_filename: str,
    file_extension: str,
    mime_type: str,
    file_size: int,
    cloudinary_public_id: str,
    cloudinary_resource_type: CloudinaryResourceType,
    cloudinary_delivery_type: CloudinaryDeliveryType,
    document_status: DocumentStatus,
    upload_status: DocumentUploadStatus,
    now: datetime,
    cloudinary_asset_id: str | None = None,
    last_error: str | None = None,
) -> dict[str, Any]:
    """Build a canonical MongoDB metadata record for a workspace document."""
    return {
        "_id": document_id,
        "workspace_id": workspace_id,
        "owner_user_id": owner_user_id,
        "original_filename": original_filename,
        "file_extension": file_extension,
        "mime_type": mime_type,
        "file_size": file_size,
        "storage_provider": "cloudinary",
        "cloudinary_asset_id": cloudinary_asset_id,
        "cloudinary_public_id": cloudinary_public_id,
        "cloudinary_resource_type": str(cloudinary_resource_type),
        "cloudinary_delivery_type": str(cloudinary_delivery_type),
        "document_status": str(document_status),
        "upload_status": str(upload_status),
        "last_error": last_error,
        "is_deleted": False,
        "created_at": now,
        "updated_at": now,
        "deleted_at": None,
    }
