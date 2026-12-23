"""Workspace-scoped MongoDB repository for document metadata and lifecycle queries."""

import math
import re
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

from app.models.collections import DOCUMENTS_COLLECTION
from app.models.enums import (
    CloudinaryDeliveryType,
    CloudinaryResourceType,
    DocumentStatus,
    DocumentUploadStatus,
)
from app.repositories.base import WorkspaceScopedRepository
from app.utils.datetime import utc_now

FILE_TYPE_FILTERS: dict[str, list[str]] = {
    "pdf": ["pdf"],
    "image": ["jpg", "jpeg", "png", "webp"],
    "document": ["doc", "docx", "txt", "rtf"],
    "spreadsheet": ["xls", "xlsx", "csv"],
    "presentation": ["ppt", "pptx"],
}

ALLOWED_SORT_FIELDS = {
    "created_at": "created_at",
    "filename": "original_filename",
    "original_filename": "original_filename",
    "file_size": "file_size",
}


class DocumentRepository(WorkspaceScopedRepository):
    """Enforces mandatory `workspace_id` isolation across all document operations."""

    collection_name = DOCUMENTS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def create_document(self, record: dict[str, Any]) -> dict[str, Any]:
        self.collection.insert_one(record)
        return record

    def find_by_id_in_workspace(
        self,
        workspace_id: str,
        document_id: str,
        *,
        include_deleted: bool = False,
    ) -> dict[str, Any] | None:
        extra: dict[str, Any] = {"_id": document_id}
        if not include_deleted:
            extra["is_deleted"] = False
        return self.find_one_in_workspace(workspace_id, extra)

    def find_available_by_ids_in_workspace(
        self,
        workspace_id: str,
        document_ids: list[str],
    ) -> list[dict[str, Any]]:
        if not document_ids:
            return []
        return self.find_many_in_workspace(
            workspace_id,
            {
                "_id": {"$in": document_ids},
                "is_deleted": False,
                "document_status": str(DocumentStatus.AVAILABLE),
            },
        )

    def count_available_documents(self, workspace_id: str) -> int:
        return self.count_in_workspace(
            workspace_id,
            {
                "is_deleted": False,
                "document_status": str(DocumentStatus.AVAILABLE),
            },
        )

    def list_documents(
        self,
        workspace_id: str,
        *,
        page: int = 1,
        limit: int = 10,
        search: str | None = None,
        file_type: str | None = None,
        status_filter: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[dict[str, Any]], int, int]:
        extra: dict[str, Any] = {"is_deleted": False}

        if search and search.strip():
            escaped = re.escape(search.strip())
            extra["original_filename"] = {"$regex": escaped, "$options": "i"}

        if file_type and file_type.strip().lower() != "all":
            normalized_type = file_type.strip().lower()
            if normalized_type in FILE_TYPE_FILTERS:
                extra["file_extension"] = {"$in": FILE_TYPE_FILTERS[normalized_type]}
            else:
                extra["file_extension"] = normalized_type

        if status_filter and status_filter.strip().lower() != "all":
            extra["document_status"] = status_filter.strip().lower()

        scoped = self._scope_filter(workspace_id, extra)
        total = self.collection.count_documents(scoped)
        total_pages = max(1, math.ceil(total / limit)) if limit > 0 else 1

        sort_field = ALLOWED_SORT_FIELDS.get(sort_by, "created_at")
        direction = ASCENDING if sort_order.lower() == "asc" else DESCENDING
        skip = (page - 1) * limit

        cursor = (
            self.collection.find(scoped)
            .sort([(sort_field, direction), ("_id", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )
        return list(cursor), total, total_pages

    def mark_available(
        self,
        *,
        workspace_id: str,
        document_id: str,
        cloudinary_asset_id: str,
        cloudinary_public_id: str,
        cloudinary_resource_type: CloudinaryResourceType,
        cloudinary_delivery_type: CloudinaryDeliveryType,
        file_size: int,
    ) -> dict[str, Any] | None:
        now = utc_now()
        self.collection.update_one(
            self._scope_filter(workspace_id, {"_id": document_id, "is_deleted": False}),
            {
                "$set": {
                    "cloudinary_asset_id": cloudinary_asset_id,
                    "cloudinary_public_id": cloudinary_public_id,
                    "cloudinary_resource_type": str(cloudinary_resource_type),
                    "cloudinary_delivery_type": str(cloudinary_delivery_type),
                    "file_size": file_size,
                    "document_status": str(DocumentStatus.AVAILABLE),
                    "upload_status": str(DocumentUploadStatus.COMPLETED),
                    "last_error": None,
                    "updated_at": now,
                }
            },
        )
        return self.find_by_id_in_workspace(workspace_id, document_id)

    def mark_status(
        self,
        *,
        workspace_id: str,
        document_id: str,
        document_status: DocumentStatus,
        upload_status: DocumentUploadStatus | None = None,
        error_message: str | None = None,
    ) -> dict[str, Any] | None:
        now = utc_now()
        updates: dict[str, Any] = {
            "document_status": str(document_status),
            "updated_at": now,
        }
        if upload_status is not None:
            updates["upload_status"] = str(upload_status)
        if error_message is not None:
            updates["last_error"] = error_message

        self.collection.update_one(
            self._scope_filter(workspace_id, {"_id": document_id, "is_deleted": False}),
            {"$set": updates},
        )
        return self.find_by_id_in_workspace(workspace_id, document_id, include_deleted=True)

    def mark_soft_deleted(
        self,
        *,
        workspace_id: str,
        document_id: str,
    ) -> dict[str, Any] | None:
        now = utc_now()
        self.collection.update_one(
            self._scope_filter(workspace_id, {"_id": document_id}),
            {
                "$set": {
                    "document_status": str(DocumentStatus.DELETED),
                    "is_deleted": True,
                    "deleted_at": now,
                    "updated_at": now,
                    "last_error": None,
                }
            },
        )
        return self.find_by_id_in_workspace(workspace_id, document_id, include_deleted=True)
