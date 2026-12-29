"""Workspace-isolated vector storage using MongoDB Atlas Vector Search or local cosine fallback."""

import math
from typing import Any

from pymongo.database import Database
from pymongo.errors import OperationFailure

from app.core.config import get_settings
from app.core.logging import logger
from app.repositories.rag_repository import KnowledgeChunkRepository
from app.schemas.rag import KnowledgeSourceItem
from app.utils.datetime import ensure_utc


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity in pure Python with dimension safety."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for a, b in zip(vec_a, vec_b):
        dot += a * b
        norm_a += a * a
        norm_b += b * b
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    if denom == 0.0:
        return 0.0
    return dot / denom


class VectorStoreService:
    """Manages workspace-scoped vector persistence, deletion, re-indexing, and similarity search."""

    def __init__(self, database: Database | None = None) -> None:
        self.chunk_repo = KnowledgeChunkRepository(database)

    def store_document_chunks(
        self,
        *,
        workspace_id: str,
        document_id: str,
        chunks: list[dict[str, Any]],
    ) -> int:
        return self.chunk_repo.replace_document_chunks(
            workspace_id=workspace_id,
            document_id=document_id,
            chunks=chunks,
        )

    def delete_document_vectors(self, workspace_id: str, document_id: str) -> int:
        return self.chunk_repo.delete_document_chunks(workspace_id, document_id)

    def list_workspace_sources(self, workspace_id: str) -> list[KnowledgeSourceItem]:
        rows = self.chunk_repo.list_sources(workspace_id)
        return [
            KnowledgeSourceItem(
                document_id=r["document_id"],
                source_filename=r["source_filename"],
                source_type=r["source_type"],
                chunk_count=int(r["chunk_count"]),
                embedding_model=r["embedding_model"],
                embedding_dim=int(r["embedding_dim"]),
                created_at=ensure_utc(r["created_at"]),
            )
            for r in rows
        ]

    def similarity_search(
        self,
        *,
        workspace_id: str,
        query_embedding: list[float],
        top_k: int = 5,
        document_ids: list[str] | None = None,
        source_types: list[str] | None = None,
    ) -> tuple[list[tuple[dict[str, Any], float]], str]:
        """Run workspace-isolated vector search via Atlas `$vectorSearch` when available, else cosine fallback."""
        settings = get_settings()
        if settings.vector_store_mode in {"atlas_vector_search", "auto"}:
            atlas_results = self._try_atlas_vector_search(
                workspace_id=workspace_id,
                query_embedding=query_embedding,
                top_k=top_k,
                index_name=settings.mongodb_vector_index_name,
                document_ids=document_ids,
                source_types=source_types,
            )
            if atlas_results is not None:
                return atlas_results, "atlas_vector_search"

        candidates = self.chunk_repo.find_candidate_chunks(
            workspace_id,
            document_ids=document_ids,
            source_types=source_types,
            limit=1000,
        )
        scored: list[tuple[dict[str, Any], float]] = []
        for doc in candidates:
            emb = doc.get("embedding")
            if isinstance(emb, list) and emb:
                sim = cosine_similarity(query_embedding, emb)
                scored.append((doc, sim))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k], "mongodb_cosine"

    def _try_atlas_vector_search(
        self,
        *,
        workspace_id: str,
        query_embedding: list[float],
        top_k: int,
        index_name: str,
        document_ids: list[str] | None,
        source_types: list[str] | None,
    ) -> list[tuple[dict[str, Any], float]] | None:
        settings = get_settings()
        if settings.vector_store_mode == "mongodb_cosine":
            return None
        match_filter: dict[str, Any] = {"workspace_id": workspace_id}
        if document_ids:
            match_filter["document_id"] = {"$in": document_ids}
        if source_types:
            match_filter["source_type"] = {"$in": source_types}

        pipeline: list[dict[str, Any]] = [
            {
                "$vectorSearch": {
                    "index": index_name,
                    "path": "embedding",
                    "queryVector": query_embedding,
                    "numCandidates": max(50, top_k * 10),
                    "limit": top_k,
                    "filter": match_filter,
                }
            },
            {
                "$addFields": {
                    "_vector_score": {"$meta": "vectorSearchScore"},
                }
            },
        ]
        try:
            rows = list(self.chunk_repo.collection.aggregate(pipeline))
            return [(row, float(row.get("_vector_score") or 0.0)) for row in rows]
        except (OperationFailure, NotImplementedError, Exception):
            if settings.vector_store_mode == "atlas_vector_search":
                logger.warning("Atlas $vectorSearch unavailable; falling back to mongodb_cosine.")
            return None
