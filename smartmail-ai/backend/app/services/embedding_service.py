"""Centralized Gemini embedding service with batching, retries, caching, and dimension checks."""

import hashlib
import time

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from pymongo.database import Database

from app.core.config import get_settings
from app.core.logging import logger
from app.repositories.rag_repository import KnowledgeChunkRepository
from app.schemas.rag import RagError


class EmbeddingService:
    """Generates and validates Gemini embeddings with transient retries and hash deduplication."""

    def __init__(self, database: Database | None = None) -> None:
        self.chunk_repo = KnowledgeChunkRepository(database)

    @property
    def model_name(self) -> str:
        return get_settings().gemini_embedding_model

    def _build_client(self) -> GoogleGenerativeAIEmbeddings:
        settings = get_settings()
        if not settings.google_api_key:
            raise RagError(
                "Gemini API key is not configured for embedding generation.",
                status_code=503,
                error_code="EMBEDDING_NOT_CONFIGURED",
            )
        return GoogleGenerativeAIEmbeddings(
            model=settings.gemini_embedding_model,
            google_api_key=settings.google_api_key,
        )

    @staticmethod
    def _validate_vectors(vectors: list[list[float]], *, expected_count: int) -> list[list[float]]:
        if len(vectors) != expected_count:
            raise RagError(
                "Embedding service returned an unexpected number of vectors.",
                status_code=502,
                error_code="EMBEDDING_COUNT_MISMATCH",
            )
        expected_dim: int | None = None
        cleaned: list[list[float]] = []
        for vec in vectors:
            if not vec:
                raise RagError(
                    "Embedding service returned an empty vector.",
                    status_code=502,
                    error_code="EMBEDDING_EMPTY",
                )
            if expected_dim is None:
                expected_dim = len(vec)
            elif len(vec) != expected_dim:
                raise RagError(
                    "Embedding dimension mismatch detected across batch.",
                    status_code=502,
                    error_code="EMBEDDING_DIM_MISMATCH",
                )
            cleaned.append([float(v) for v in vec])
        return cleaned

    def embed_texts(
        self,
        texts: list[str],
        *,
        workspace_id: str | None = None,
        batch_size: int = 32,
    ) -> list[list[float]]:
        """Embed a batch of texts, reusing cached workspace embeddings by SHA-256 content hash."""
        if not texts:
            return []
        sanitized = [str(t or "").strip() for t in texts]
        if any(not t for t in sanitized):
            raise RagError("Cannot generate embeddings for empty text chunk.", status_code=400)

        results: list[list[float] | None] = [None] * len(sanitized)
        missing_indices: list[int] = []
        model = self.model_name

        if workspace_id:
            for idx, content in enumerate(sanitized):
                h = hashlib.sha256(content.encode("utf-8")).hexdigest()
                cached = self.chunk_repo.find_cached_embedding(workspace_id, h, model)
                if cached is not None:
                    results[idx] = cached
                else:
                    missing_indices.append(idx)
        else:
            missing_indices = list(range(len(sanitized)))

        if missing_indices:
            client = self._build_client()
            for start in range(0, len(missing_indices), max(1, batch_size)):
                batch_idxs = missing_indices[start : start + batch_size]
                batch_texts = [sanitized[i] for i in batch_idxs]
                vectors = self._embed_batch_with_retry(client, batch_texts)
                validated = self._validate_vectors(vectors, expected_count=len(batch_texts))
                for target_idx, vec in zip(batch_idxs, validated):
                    results[target_idx] = vec

        final: list[list[float]] = []
        expected_dim: int | None = None
        for vec in results:
            if vec is None:
                raise RagError("Incomplete embedding generation result.", status_code=502)
            if expected_dim is None:
                expected_dim = len(vec)
            elif len(vec) != expected_dim:
                raise RagError("Inconsistent embedding dimensions between cached and new vectors.", status_code=502)
            final.append(vec)
        return final

    def embed_query(self, query: str) -> list[float]:
        """Generate a single query embedding vector with transient retries."""
        cleaned = str(query or "").strip()
        if not cleaned:
            raise RagError("Query cannot be empty.", status_code=400)
        client = self._build_client()
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                vec = client.embed_query(cleaned)
                validated = self._validate_vectors([vec], expected_count=1)
                return validated[0]
            except RagError:
                raise
            except Exception as exc:
                last_exc = exc
                logger.warning("Gemini query embedding attempt %d failed (%s).", attempt + 1, type(exc).__name__)
                if attempt < 2:
                    time.sleep(0.5 * (2**attempt))
        raise RagError(
            "Embedding generation failed due to an upstream error.",
            status_code=502,
            error_code="EMBEDDING_FAILED",
        ) from last_exc

    @staticmethod
    def _embed_batch_with_retry(
        client: GoogleGenerativeAIEmbeddings,
        batch_texts: list[str],
    ) -> list[list[float]]:
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                return client.embed_documents(batch_texts)
            except Exception as exc:
                last_exc = exc
                logger.warning("Gemini batch embedding attempt %d failed (%s).", attempt + 1, type(exc).__name__)
                if attempt < 2:
                    time.sleep(0.5 * (2**attempt))
        raise RagError(
            "Batch embedding generation failed due to an upstream error.",
            status_code=502,
            error_code="EMBEDDING_FAILED",
        ) from last_exc
