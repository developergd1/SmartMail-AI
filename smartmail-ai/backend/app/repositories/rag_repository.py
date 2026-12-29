"""Workspace-scoped MongoDB repositories for RAG datasets, knowledge chunks, and enrichments."""

import math
import re
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.models.collections import (
    DATASET_RECIPIENTS_COLLECTION,
    ENRICHMENT_RECORDS_COLLECTION,
    KNOWLEDGE_CHUNKS_COLLECTION,
    UPLOADED_DATASETS_COLLECTION,
)
from app.repositories.base import WorkspaceScopedRepository
from app.utils.datetime import utc_now


class UploadedDatasetRepository(WorkspaceScopedRepository):
    """Stores metadata and statistics for uploaded Excel/CSV datasets."""

    collection_name = UPLOADED_DATASETS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def create_dataset(self, doc: dict[str, Any]) -> dict[str, Any]:
        self.collection.insert_one(doc)
        return doc

    def find_owned(self, workspace_id: str, owner_user_id: str, dataset_id: str) -> dict[str, Any] | None:
        return self.find_one_in_workspace(
            workspace_id,
            {"_id": dataset_id, "owner_user_id": owner_user_id},
        )

    def list_owned(self, workspace_id: str, owner_user_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        return list(
            self.collection.find(
                self._scope_filter(workspace_id, {"owner_user_id": owner_user_id})
            )
            .sort([("created_at", DESCENDING)])
            .limit(max(1, min(limit, 100)))
        )

    def update_dataset(self, workspace_id: str, owner_user_id: str, dataset_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        updates["updated_at"] = utc_now()
        self.update_one_in_workspace(
            workspace_id,
            {"_id": dataset_id, "owner_user_id": owner_user_id},
            {"$set": updates},
        )
        return self.find_owned(workspace_id, owner_user_id, dataset_id)

    def delete_owned(self, workspace_id: str, owner_user_id: str, dataset_id: str) -> bool:
        return self.delete_one_in_workspace(
            workspace_id,
            {"_id": dataset_id, "owner_user_id": owner_user_id},
        ) > 0


class DatasetRecipientRepository(WorkspaceScopedRepository):
    """Stores structured recipient rows for deterministic querying, filtering, and analytics."""

    collection_name = DATASET_RECIPIENTS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def replace_for_dataset(self, workspace_id: str, dataset_id: str, docs: list[dict[str, Any]]) -> None:
        self.collection.delete_many(
            self._scope_filter(workspace_id, {"dataset_id": dataset_id})
        )
        chunk_size = 500
        for idx in range(0, len(docs), chunk_size):
            self.collection.insert_many(docs[idx : idx + chunk_size])

    def delete_for_dataset(self, workspace_id: str, dataset_id: str) -> int:
        res = self.collection.delete_many(
            self._scope_filter(workspace_id, {"dataset_id": dataset_id})
        )
        return res.deleted_count

    @staticmethod
    def _build_filter_clause(
        *,
        dataset_id: str,
        industry: str | None = None,
        designation: str | None = None,
        location: str | None = None,
        company: str | None = None,
        validation_status: str = "all",
        search: str | None = None,
    ) -> dict[str, Any]:
        extra: dict[str, Any] = {"dataset_id": dataset_id}
        if validation_status and validation_status != "all":
            extra["validation_status"] = validation_status
        if industry and industry.strip():
            extra["industry"] = {"$regex": re.escape(industry.strip()), "$options": "i"}
        if designation and designation.strip():
            extra["designation"] = {"$regex": re.escape(designation.strip()), "$options": "i"}
        if location and location.strip():
            extra["location"] = {"$regex": re.escape(location.strip()), "$options": "i"}
        if company and company.strip():
            extra["company"] = {"$regex": re.escape(company.strip()), "$options": "i"}
        if search and search.strip():
            escaped = re.escape(search.strip())
            rx = {"$regex": escaped, "$options": "i"}
            extra["$or"] = [
                {"email": rx},
                {"name": rx},
                {"company": rx},
                {"designation": rx},
                {"industry": rx},
                {"location": rx},
            ]
        return extra

    def list_paginated(
        self,
        workspace_id: str,
        *,
        dataset_id: str,
        page: int = 1,
        limit: int = 20,
        industry: str | None = None,
        designation: str | None = None,
        location: str | None = None,
        company: str | None = None,
        validation_status: str = "all",
        search: str | None = None,
    ) -> tuple[list[dict[str, Any]], int, int]:
        extra = self._build_filter_clause(
            dataset_id=dataset_id,
            industry=industry,
            designation=designation,
            location=location,
            company=company,
            validation_status=validation_status,
            search=search,
        )
        scoped = self._scope_filter(workspace_id, extra)
        total = self.collection.count_documents(scoped)
        total_pages = max(1, math.ceil(total / limit)) if total else 1
        skip = (max(1, page) - 1) * limit
        docs = list(
            self.collection.find(scoped)
            .sort([("row_number", ASCENDING), ("_id", ASCENDING)])
            .skip(skip)
            .limit(limit)
        )
        return docs, total, total_pages

    def find_filtered(
        self,
        workspace_id: str,
        *,
        dataset_id: str,
        industry: str | None = None,
        designation: str | None = None,
        location: str | None = None,
        company: str | None = None,
        validation_status: str = "all",
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        extra = self._build_filter_clause(
            dataset_id=dataset_id,
            industry=industry,
            designation=designation,
            location=location,
            company=company,
            validation_status=validation_status,
        )
        return list(
            self.collection.find(self._scope_filter(workspace_id, extra))
            .sort([("row_number", ASCENDING)])
            .limit(max(1, limit))
        )

    def compute_stats(self, workspace_id: str, dataset_id: str) -> dict[str, Any]:
        docs = list(
            self.collection.find(
                self._scope_filter(workspace_id, {"dataset_id": dataset_id}),
                {
                    "validation_status": 1,
                    "company": 1,
                    "industry": 1,
                    "location": 1,
                    "designation": 1,
                },
            )
        )
        valid_rows = 0
        invalid_rows = 0
        duplicate_rows = 0
        missing_email_rows = 0
        companies: set[str] = set()
        industries: dict[str, int] = {}
        locations: dict[str, int] = {}
        designations: dict[str, int] = {}

        for d in docs:
            st = str(d.get("validation_status") or "")
            if st == "valid":
                valid_rows += 1
            elif st == "invalid":
                invalid_rows += 1
            elif st == "duplicate":
                duplicate_rows += 1
            elif st == "missing_email":
                missing_email_rows += 1

            comp = str(d.get("company") or "").strip()
            if comp:
                companies.add(comp.lower())
            ind = str(d.get("industry") or "").strip()
            if ind:
                industries[ind] = industries.get(ind, 0) + 1
            loc = str(d.get("location") or "").strip()
            if loc:
                locations[loc] = locations.get(loc, 0) + 1
            des = str(d.get("designation") or "").strip()
            if des:
                designations[des] = designations.get(des, 0) + 1

        return {
            "total_rows": len(docs),
            "valid_rows": valid_rows,
            "invalid_rows": invalid_rows,
            "duplicate_rows": duplicate_rows,
            "missing_email_rows": missing_email_rows,
            "unique_companies": len(companies),
            "industries": dict(sorted(industries.items(), key=lambda kv: (-kv[1], kv[0]))),
            "locations": dict(sorted(locations.items(), key=lambda kv: (-kv[1], kv[0]))),
            "designations": dict(sorted(designations.items(), key=lambda kv: (-kv[1], kv[0]))),
        }


class KnowledgeChunkRepository(WorkspaceScopedRepository):
    """Stores workspace-isolated knowledge chunks and embedding vectors."""

    collection_name = KNOWLEDGE_CHUNKS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    def replace_document_chunks(
        self,
        *,
        workspace_id: str,
        document_id: str,
        chunks: list[dict[str, Any]],
    ) -> int:
        self.collection.delete_many(
            self._scope_filter(workspace_id, {"document_id": document_id})
        )
        if not chunks:
            return 0
        self.collection.insert_many(chunks)
        return len(chunks)

    def delete_document_chunks(self, workspace_id: str, document_id: str) -> int:
        res = self.collection.delete_many(
            self._scope_filter(workspace_id, {"document_id": document_id})
        )
        return res.deleted_count

    def find_cached_embedding(
        self,
        workspace_id: str,
        content_hash: str,
        embedding_model: str,
    ) -> list[float] | None:
        doc = self.find_one_in_workspace(
            workspace_id,
            {"content_hash": content_hash, "embedding_model": embedding_model},
        )
        if doc and isinstance(doc.get("embedding"), list) and doc["embedding"]:
            return [float(x) for x in doc["embedding"]]
        return None

    def find_candidate_chunks(
        self,
        workspace_id: str,
        *,
        document_ids: list[str] | None = None,
        source_types: list[str] | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        extra: dict[str, Any] = {}
        if document_ids:
            extra["document_id"] = {"$in": document_ids}
        if source_types:
            extra["source_type"] = {"$in": source_types}
        return list(
            self.collection.find(self._scope_filter(workspace_id, extra))
            .sort([("created_at", DESCENDING)])
            .limit(max(1, min(limit, 2000)))
        )

    def list_sources(self, workspace_id: str) -> list[dict[str, Any]]:
        docs = list(
            self.collection.find(
                self._scope_filter(workspace_id),
                {
                    "document_id": 1,
                    "source_filename": 1,
                    "source_type": 1,
                    "embedding_model": 1,
                    "embedding_dim": 1,
                    "created_at": 1,
                },
            ).sort([("created_at", DESCENDING)])
        )
        grouped: dict[str, dict[str, Any]] = {}
        for d in docs:
            doc_id = str(d["document_id"])
            if doc_id not in grouped:
                grouped[doc_id] = {
                    "document_id": doc_id,
                    "source_filename": str(d.get("source_filename") or doc_id),
                    "source_type": str(d.get("source_type") or "document"),
                    "chunk_count": 0,
                    "embedding_model": str(d.get("embedding_model") or "unknown"),
                    "embedding_dim": int(d.get("embedding_dim") or 0),
                    "created_at": d["created_at"],
                }
            grouped[doc_id]["chunk_count"] += 1
        return list(grouped.values())


class EnrichmentRecordRepository(WorkspaceScopedRepository):
    """Stores workspace-scoped verified public company enrichment cache records."""

    collection_name = ENRICHMENT_RECORDS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    @staticmethod
    def normalize_company(name: str) -> str:
        return re.sub(r"\s+", " ", name.strip().lower())

    def find_by_company(self, workspace_id: str, company_name: str) -> dict[str, Any] | None:
        return self.find_one_in_workspace(
            workspace_id,
            {"normalized_company": self.normalize_company(company_name)},
        )

    def upsert_record(self, doc: dict[str, Any]) -> dict[str, Any]:
        ws_id = str(doc["workspace_id"])
        norm = self.normalize_company(str(doc["company_name"]))
        now = utc_now()
        existing = self.find_by_company(ws_id, norm)
        if existing is not None:
            updates = {
                "dataset_id": doc.get("dataset_id") or existing.get("dataset_id"),
                "recipient_id": doc.get("recipient_id") or existing.get("recipient_id"),
                "company_name": doc["company_name"],
                "enriched_data": doc.get("enriched_data") or {},
                "source_urls": doc.get("source_urls") or [],
                "source_titles": doc.get("source_titles") or [],
                "extracted_text": doc.get("extracted_text") or "",
                "verification_status": doc.get("verification_status") or "partial",
                "confidence": float(doc.get("confidence") or 0.0),
                "retrieved_at": doc.get("retrieved_at") or now,
                "updated_at": now,
            }
            self.update_one_in_workspace(ws_id, {"_id": existing["_id"]}, {"$set": updates})
            return self.find_one_in_workspace(ws_id, {"_id": existing["_id"]}) or existing

        doc["normalized_company"] = norm
        doc["created_at"] = now
        doc["updated_at"] = now
        try:
            self.collection.insert_one(doc)
        except DuplicateKeyError:
            found = self.find_by_company(ws_id, norm)
            if found:
                return found
            raise
        return doc

    def list_records(
        self,
        workspace_id: str,
        *,
        dataset_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        extra: dict[str, Any] = {}
        if dataset_id:
            extra["dataset_id"] = dataset_id
        return list(
            self.collection.find(self._scope_filter(workspace_id, extra))
            .sort([("retrieved_at", DESCENDING)])
            .limit(max(1, min(limit, 200)))
        )
