"""Workspace-isolated API routes for RAG datasets, knowledge indexing, retrieval, enrichment, and assistant."""

from typing import Any

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status

from app.api.dependencies.auth import AuthContext, require_approved_user
from app.middleware.rate_limiter import enforce_rate_limit
from app.repositories.document_repository import DocumentRepository
from app.schemas.rag import (
    DatasetCreateCampaignRequest,
    DatasetMappingUpdateRequest,
    DatasetQueryRequest,
    EnrichmentTargetRequest,
    RagAssistantChatRequest,
    RagError,
    RagRetrieveRequest,
)
from app.services.campaign_service import serialize_campaign
from app.services.cloudinary_storage_service import CloudinaryStorageService
from app.services.dataset_analysis_service import DatasetAnalysisService
from app.services.document_chunking_service import (
    build_chunk_records,
    extract_document_text,
    split_text_recursive,
)
from app.services.embedding_service import EmbeddingService
from app.services.rag_assistant_service import RagAssistantService
from app.services.retriever_service import RetrieverService
from app.services.vector_store_service import VectorStoreService
from app.services.web_research_service import WebResearchService

router = APIRouter(prefix="/rag", tags=["RAG Intelligence"])


# --- Phase 3: Excel / CSV Datasets ---


@router.post("/datasets/upload", summary="Upload and analyze an Excel/CSV recipient dataset")
async def upload_rag_dataset(
    request: Request,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, scope="rag_upload", max_attempts=20, window_seconds=300, subject_key=auth.user_id)
    content = await file.read()
    service = DatasetAnalysisService()
    data = service.upload_and_analyze(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        filename=file.filename or "",
        content_type=file.content_type,
        content=content,
    )
    return {"success": True, "message": "Dataset uploaded and analyzed.", "data": data.model_dump()}


@router.get("/datasets", summary="List workspace uploaded datasets")
def list_rag_datasets(
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    service = DatasetAnalysisService()
    items = service.list_datasets(auth.workspace_id, auth.user_id)
    return {"success": True, "data": [i.model_dump() for i in items]}


@router.get("/datasets/{dataset_id}", summary="Get dataset metadata and deterministic summary statistics")
def get_rag_dataset(
    dataset_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    service = DatasetAnalysisService()
    item = service.get_dataset(auth.workspace_id, auth.user_id, dataset_id)
    return {"success": True, "data": item.model_dump()}


@router.put("/datasets/{dataset_id}/mapping", summary="Override spreadsheet column mapping manually")
def update_rag_dataset_mapping(
    dataset_id: str,
    payload: DatasetMappingUpdateRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    service = DatasetAnalysisService()
    item = service.apply_manual_mapping(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        dataset_id=dataset_id,
        payload=payload,
    )
    return {"success": True, "message": "Column mapping updated.", "data": item.model_dump()}


@router.get("/datasets/{dataset_id}/recipients", summary="Filter and paginate structured dataset recipients")
def list_rag_dataset_recipients(
    dataset_id: str,
    page: int = Query(default=1, ge=1, le=2000),
    limit: int = Query(default=20, ge=1, le=100),
    industry: str | None = Query(default=None, max_length=120),
    designation: str | None = Query(default=None, max_length=120),
    location: str | None = Query(default=None, max_length=120),
    company: str | None = Query(default=None, max_length=150),
    validation_status: str = Query(default="all"),
    search: str | None = Query(default=None, max_length=120),
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    service = DatasetAnalysisService()
    page_data = service.list_recipients(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        dataset_id=dataset_id,
        page=page,
        limit=limit,
        industry=industry,
        designation=designation,
        location=location,
        company=company,
        validation_status=validation_status,
        search=search,
    )
    return {"success": True, "data": page_data.model_dump()}


@router.post("/datasets/{dataset_id}/query", summary="Run deterministic structured query over dataset")
def query_rag_dataset(
    dataset_id: str,
    payload: DatasetQueryRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    service = DatasetAnalysisService()
    data = service.run_structured_query(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        dataset_id=dataset_id,
        payload=payload,
    )
    return {"success": True, "data": data.model_dump()}


@router.delete("/datasets/{dataset_id}", summary="Delete dataset and all associated structured rows")
def delete_rag_dataset(
    dataset_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    service = DatasetAnalysisService()
    service.delete_dataset(auth.workspace_id, auth.user_id, dataset_id)
    return {"success": True, "message": "Dataset deleted."}


@router.post(
    "/datasets/{dataset_id}/create-campaign",
    status_code=status.HTTP_201_CREATED,
    summary="Create a DRAFT Individual Bulk Campaign from filtered dataset recipients (never auto-sends)",
)
def create_campaign_from_dataset(
    dataset_id: str,
    payload: DatasetCreateCampaignRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    service = DatasetAnalysisService()
    doc = service.create_campaign_draft_from_dataset(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        dataset_id=dataset_id,
        payload=payload,
    )
    return {
        "success": True,
        "message": "Draft Individual Bulk Campaign created. Review and confirm before sending.",
        "data": serialize_campaign(doc).model_dump(),
    }


# --- Phase 4-7: Knowledge Base Indexing, Vectors & Hybrid Retrieval ---


@router.post("/knowledge/upload", summary="Upload, chunk, embed, and index a knowledge document")
async def upload_knowledge_document(
    request: Request,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, scope="rag_knowledge", max_attempts=20, window_seconds=300, subject_key=auth.user_id)
    from uuid import uuid4

    content = await file.read()
    cleaned_text, ext = extract_document_text(
        filename=file.filename or "",
        content_type=file.content_type,
        content=content,
    )
    chunks = split_text_recursive(cleaned_text)
    embed_svc = EmbeddingService()
    try:
        vectors = embed_svc.embed_texts(chunks, workspace_id=auth.workspace_id)
        model_used = embed_svc.model_name
    except RagError:
        # Preserve keyword-searchable chunks if Gemini embedding key is unconfigured
        vectors = [[] for _ in chunks]
        model_used = "keyword_only"

    doc_id = f"kb:{uuid4()}"
    records = build_chunk_records(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        document_id=doc_id,
        source_filename=file.filename or f"document.{ext}",
        source_type="document",
        text=cleaned_text,
        embeddings=vectors,
        embedding_model=model_used,
        metadata={"file_extension": ext},
        chunks=chunks,
    )
    store = VectorStoreService()
    count = store.store_document_chunks(
        workspace_id=auth.workspace_id,
        document_id=doc_id,
        chunks=records,
    )
    return {
        "success": True,
        "message": f"Indexed {count} chunk(s) from '{file.filename}'.",
        "data": {
            "document_id": doc_id,
            "source_filename": file.filename,
            "chunk_count": count,
            "embedding_model": model_used,
            "embedding_dim": len(vectors[0]) if vectors else 0,
        },
    }


@router.post("/knowledge/index-document/{document_id}", summary="Index or re-index an existing workspace document")
def index_existing_workspace_document(
    document_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    doc_repo = DocumentRepository()
    doc = doc_repo.find_by_id_in_workspace(auth.workspace_id, document_id)
    if doc is None or str(doc.get("owner_user_id")) != auth.user_id or doc.get("is_deleted"):
        raise RagError("Document not found in your workspace.", status_code=404, error_code="DOCUMENT_NOT_FOUND")

    storage = CloudinaryStorageService()
    import httpx

    signed_url, _ = storage.generate_signed_delivery_url(
        public_id=str(doc["cloudinary_public_id"]),
        resource_type=doc["cloudinary_resource_type"],
        delivery_type=doc["cloudinary_delivery_type"],
    )
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(signed_url)
        if resp.status_code != 200:
            raise RagError("Unable to retrieve document content from storage.", status_code=502)
        content = resp.content

    cleaned_text, ext = extract_document_text(
        filename=str(doc["original_filename"]),
        content_type=doc.get("mime_type"),
        content=content,
    )
    chunks = split_text_recursive(cleaned_text)
    embed_svc = EmbeddingService()
    try:
        vectors = embed_svc.embed_texts(chunks, workspace_id=auth.workspace_id)
        model_used = embed_svc.model_name
    except RagError:
        vectors = [[] for _ in chunks]
        model_used = "keyword_only"

    records = build_chunk_records(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        document_id=document_id,
        source_filename=str(doc["original_filename"]),
        source_type="document",
        text=cleaned_text,
        embeddings=vectors,
        embedding_model=model_used,
        metadata={"file_extension": ext},
        chunks=chunks,
    )
    store = VectorStoreService()
    count = store.store_document_chunks(
        workspace_id=auth.workspace_id,
        document_id=document_id,
        chunks=records,
    )
    return {
        "success": True,
        "message": f"Re-indexed {count} chunk(s).",
        "data": {"document_id": document_id, "chunk_count": count, "embedding_model": model_used},
    }


@router.get("/knowledge/sources", summary="List indexed workspace knowledge sources")
def list_knowledge_sources(
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    store = VectorStoreService()
    items = store.list_workspace_sources(auth.workspace_id)
    return {"success": True, "data": [i.model_dump() for i in items]}


@router.delete("/knowledge/sources/{document_id}", summary="Delete indexed chunks and vectors for a document")
def delete_knowledge_source(
    document_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    store = VectorStoreService()
    deleted = store.delete_document_vectors(auth.workspace_id, document_id)
    return {"success": True, "message": f"Removed {deleted} indexed chunk(s).", "deleted_count": deleted}


@router.post("/retrieve", summary="Run semantic, keyword, or hybrid RAG retrieval")
def retrieve_knowledge(
    payload: RagRetrieveRequest,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    retriever = RetrieverService()
    data = retriever.retrieve(
        workspace_id=auth.workspace_id,
        query=payload.query,
        mode=payload.mode,
        top_k=payload.top_k,
        similarity_threshold=payload.similarity_threshold,
        document_ids=payload.document_ids,
        source_types=payload.source_types,
    )
    return {"success": True, "data": data.model_dump()}


# --- Phase 9: Public Web Research & Company Enrichment ---


@router.post("/enrich", summary="Run optional public company web research with caching and provenance")
def enrich_companies(
    payload: EnrichmentTargetRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, scope="rag_enrich", max_attempts=15, window_seconds=300, subject_key=auth.user_id)
    service = WebResearchService()
    if payload.dataset_id and not payload.company_name:
        items = service.enrich_dataset_companies(
            workspace_id=auth.workspace_id,
            owner_user_id=auth.user_id,
            dataset_id=payload.dataset_id,
            max_companies=payload.max_companies,
            force_refresh=payload.force_refresh,
        )
        return {"success": True, "data": [i.model_dump() for i in items]}

    if not payload.company_name:
        raise RagError("Provide either dataset_id or company_name.", status_code=400)
    item = service.enrich_company(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        company_name=payload.company_name,
        website_url=payload.website_url,
        dataset_id=payload.dataset_id,
        force_refresh=payload.force_refresh,
    )
    return {"success": True, "data": [item.model_dump()]}


@router.get("/enrichments", summary="List cached workspace company enrichment records")
def list_enrichments(
    dataset_id: str | None = Query(default=None, max_length=120),
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    service = WebResearchService()
    items = service.list_enrichments(auth.workspace_id, dataset_id=dataset_id)
    return {"success": True, "data": [i.model_dump() for i in items]}


# --- Phase 10: RAG-Powered AI Assistant ---


@router.post("/assistant/chat", summary="Query the RAG-powered AI Assistant with allowlisted tools")
def rag_assistant_chat(
    payload: RagAssistantChatRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, scope="rag_assistant", max_attempts=30, window_seconds=300, subject_key=auth.user_id)
    service = RagAssistantService()
    data = service.handle_chat(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        payload=payload,
    )
    return {"success": True, "data": data.model_dump()}
