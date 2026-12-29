"""Centralized semantic, keyword, and hybrid RAG retriever with LangChain BaseRetriever adapter."""

import re
from typing import Any

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict
from pymongo.database import Database

from app.core.config import get_settings
from app.repositories.rag_repository import KnowledgeChunkRepository
from app.schemas.rag import RagRetrieveResponseData, RetrievedChunkItem
from app.services.embedding_service import EmbeddingService
from app.services.vector_store_service import VectorStoreService

_WORD_RE = re.compile(r"[a-zA-Z0-9]{2,}")
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "have", "has", "had", "not", "but", "you", "your", "our", "all", "can",
        "will", "into", "about", "what", "when", "where", "which", "how", "who",
        "their", "there", "them", "been", "more", "some", "such", "than", "then",
        "also", "just", "over", "only", "make", "like", "write", "email", "create",
    }
)


def tokenize_keywords(text: str) -> list[str]:
    return [tok for tok in _WORD_RE.findall((text or "").lower()) if tok not in _STOPWORDS]


def compute_keyword_score(query_tokens: list[str], content: str) -> float:
    """Compute normalized lexical overlap + frequency score in [0.0, 1.0]."""
    if not query_tokens or not content:
        return 0.0
    content_tokens = tokenize_keywords(content)
    if not content_tokens:
        return 0.0
    content_set = set(content_tokens)
    unique_query = list(dict.fromkeys(query_tokens))
    matched = [t for t in unique_query if t in content_set]
    if not matched:
        return 0.0
    coverage = len(matched) / len(unique_query)
    tf_boost = min(1.0, sum(content_tokens.count(t) for t in matched) / (len(matched) * 3.0))
    return round(0.75 * coverage + 0.25 * tf_boost, 4)


class RetrieverService:
    """Workspace-isolated hybrid retriever combining vector similarity and keyword ranking."""

    def __init__(
        self,
        database: Database | None = None,
        *,
        embedding_service: EmbeddingService | None = None,
        vector_store: VectorStoreService | None = None,
    ) -> None:
        self.chunk_repo = KnowledgeChunkRepository(database)
        self.embedding_service = embedding_service or EmbeddingService(database)
        self.vector_store = vector_store or VectorStoreService(database)

    def retrieve(
        self,
        *,
        workspace_id: str,
        query: str,
        mode: str = "hybrid",
        top_k: int | None = None,
        similarity_threshold: float | None = None,
        document_ids: list[str] | None = None,
        source_types: list[str] | None = None,
    ) -> RagRetrieveResponseData:
        settings = get_settings()
        k = top_k if top_k is not None else settings.rag_top_k
        threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else settings.rag_similarity_threshold
        )
        effective_mode = mode if mode in {"hybrid", "semantic", "keyword"} else "hybrid"

        candidates = self.chunk_repo.find_candidate_chunks(
            workspace_id,
            document_ids=document_ids,
            source_types=source_types,
            limit=1000,
        )
        if not candidates:
            return RagRetrieveResponseData(
                query=query,
                mode=effective_mode,
                vector_backend="none",
                total_candidates=0,
                results=[],
            )

        query_tokens = tokenize_keywords(query)
        semantic_map: dict[str, float] = {}
        vector_backend = "keyword_only"

        if effective_mode in {"semantic", "hybrid"}:
            try:
                query_vec = self.embedding_service.embed_query(query)
                sem_hits, vector_backend = self.vector_store.similarity_search(
                    workspace_id=workspace_id,
                    query_embedding=query_vec,
                    top_k=max(k * 4, 20),
                    document_ids=document_ids,
                    source_types=source_types,
                )
                for doc, sim in sem_hits:
                    semantic_map[str(doc["_id"])] = max(0.0, float(sim))
            except Exception:
                # If embeddings are unconfigured (e.g. offline/missing key), degrade honestly to keyword ranking
                vector_backend = "keyword_fallback"
                if effective_mode == "semantic":
                    effective_mode = "keyword"

        ranked: list[RetrievedChunkItem] = []
        for doc in candidates:
            cid = str(doc["_id"])
            content = str(doc.get("content") or "")
            sem_score = semantic_map.get(cid, 0.0)
            kw_score = compute_keyword_score(query_tokens, content)

            if effective_mode == "semantic":
                final_score = sem_score
            elif effective_mode == "keyword":
                final_score = kw_score
            else:
                if vector_backend in {"keyword_fallback", "keyword_only"}:
                    final_score = kw_score
                else:
                    final_score = round(0.65 * sem_score + 0.35 * kw_score, 4)

            if final_score < threshold and kw_score < threshold:
                continue

            ranked.append(
                RetrievedChunkItem(
                    chunk_id=cid,
                    document_id=str(doc["document_id"]),
                    source_filename=str(doc.get("source_filename") or doc["document_id"]),
                    source_type=str(doc.get("source_type") or "document"),
                    chunk_index=int(doc.get("chunk_index") or 0),
                    content=content,
                    score=round(final_score, 4),
                    semantic_score=round(sem_score, 4),
                    keyword_score=round(kw_score, 4),
                    metadata=dict(doc.get("metadata") or {}),
                )
            )

        ranked.sort(key=lambda item: item.score, reverse=True)
        return RagRetrieveResponseData(
            query=query,
            mode=effective_mode,
            vector_backend=vector_backend,
            total_candidates=len(candidates),
            results=ranked[:k],
        )

    def as_langchain_retriever(
        self,
        *,
        workspace_id: str,
        mode: str = "hybrid",
        top_k: int = 5,
        document_ids: list[str] | None = None,
    ) -> BaseRetriever:
        return SmartMailWorkspaceRetriever(
            retriever_service=self,
            workspace_id=workspace_id,
            mode=mode,
            top_k=top_k,
            document_ids=document_ids,
        )


class SmartMailWorkspaceRetriever(BaseRetriever):
    """LangChain BaseRetriever bound strictly to one authenticated workspace."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    retriever_service: Any
    workspace_id: str
    mode: str = "hybrid"
    top_k: int = 5
    document_ids: list[str] | None = None

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun,
    ) -> list[Document]:
        _ = run_manager
        response = self.retriever_service.retrieve(
            workspace_id=self.workspace_id,
            query=query,
            mode=self.mode,
            top_k=self.top_k,
            document_ids=self.document_ids,
        )
        return [
            Document(
                page_content=item.content,
                metadata={
                    "chunk_id": item.chunk_id,
                    "document_id": item.document_id,
                    "source_filename": item.source_filename,
                    "source_type": item.source_type,
                    "score": item.score,
                    **item.metadata,
                },
            )
            for item in response.results
        ]
