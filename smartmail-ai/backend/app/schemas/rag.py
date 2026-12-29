"""Pydantic schemas for SmartMail AI RAG, Datasets, Knowledge Base, Enrichment, and Assistant."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import EmailBodyType


class RagError(Exception):
    """Sanitized domain exception for RAG, dataset, and enrichment operations."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: str = "RAG_ERROR",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


class DatasetColumnMapping(BaseModel):
    """Detected or user-confirmed spreadsheet column mappings."""

    email: str | None = None
    name: str | None = None
    company: str | None = None
    designation: str | None = None
    industry: str | None = None
    location: str | None = None


class DatasetSummaryStats(BaseModel):
    """Deterministic MongoDB statistics for an uploaded dataset."""

    total_rows: int = 0
    valid_rows: int = 0
    invalid_rows: int = 0
    duplicate_rows: int = 0
    missing_email_rows: int = 0
    unique_companies: int = 0
    industries: dict[str, int] = Field(default_factory=dict)
    locations: dict[str, int] = Field(default_factory=dict)
    designations: dict[str, int] = Field(default_factory=dict)


class UploadedDatasetItem(BaseModel):
    """Metadata and analytics snapshot for an uploaded spreadsheet dataset."""

    id: str
    workspace_id: str
    owner_user_id: str
    filename: str
    file_type: Literal["csv", "xlsx", "xls"]
    sheet_names: list[str] = Field(default_factory=list)
    selected_sheets: list[str] = Field(default_factory=list)
    headers: list[str] = Field(default_factory=list)
    column_mapping: DatasetColumnMapping
    mapping_uncertain: bool = False
    available_placeholders: list[str] = Field(default_factory=list)
    processing_status: Literal["ready", "needs_mapping", "failed"] = "ready"
    stats: DatasetSummaryStats
    created_at: datetime
    updated_at: datetime


class DatasetMappingUpdateRequest(BaseModel):
    """Manual override for spreadsheet column mapping."""

    email_column: str = Field(..., min_length=1, max_length=120)
    name_column: str | None = Field(default=None, max_length=120)
    company_column: str | None = Field(default=None, max_length=120)
    designation_column: str | None = Field(default=None, max_length=120)
    industry_column: str | None = Field(default=None, max_length=120)
    location_column: str | None = Field(default=None, max_length=120)


class DatasetRecipientItem(BaseModel):
    """Normalized structured recipient row stored in `dataset_recipients`."""

    id: str
    dataset_id: str
    row_number: int
    email: str | None = None
    name: str | None = None
    company: str | None = None
    designation: str | None = None
    industry: str | None = None
    location: str | None = None
    structured_data: dict[str, str] = Field(default_factory=dict)
    validation_status: Literal["valid", "invalid", "duplicate", "missing_email"]
    validation_reason: str | None = None


class DatasetRecipientPage(BaseModel):
    items: list[DatasetRecipientItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    limit: int = 20
    total_pages: int = 1


class DatasetQueryRequest(BaseModel):
    """Deterministic structured query over an uploaded dataset."""

    operation: Literal[
        "summary",
        "filter",
        "group_by_industry",
        "group_by_location",
        "missing_emails",
        "unique_companies",
    ] = "summary"
    industry: str | None = Field(default=None, max_length=120)
    designation: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    company: str | None = Field(default=None, max_length=150)
    validation_status: Literal["all", "valid", "invalid", "duplicate", "missing_email"] = "all"
    limit: int = Field(default=50, ge=1, le=500)


class DatasetQueryResponseData(BaseModel):
    dataset_id: str
    operation: str
    count: int
    summary: dict[str, Any] = Field(default_factory=dict)
    groups: dict[str, int] = Field(default_factory=dict)
    companies: list[str] = Field(default_factory=list)
    recipients: list[DatasetRecipientItem] = Field(default_factory=list)


class DatasetCreateCampaignRequest(BaseModel):
    """Create a DRAFT Individual Bulk Campaign from filtered dataset recipients (never auto-sends)."""

    campaign_name: str = Field(..., min_length=2, max_length=150)
    sender_account_id: str | None = Field(default=None, max_length=120)
    subject_template: str = Field(default="", max_length=300)
    body_template: str = Field(default="", max_length=200000)
    body_format: EmailBodyType = EmailBodyType.TEXT
    industry: str | None = Field(default=None, max_length=120)
    designation: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    company: str | None = Field(default=None, max_length=150)
    include_enrichment_placeholders: bool = True


class KnowledgeSourceItem(BaseModel):
    """Indexed document or enrichment source summary inside the workspace vector store."""

    document_id: str
    source_filename: str
    source_type: Literal["document", "enrichment", "dataset_summary"]
    chunk_count: int
    embedding_model: str
    embedding_dim: int
    created_at: datetime


class RetrievedChunkItem(BaseModel):
    """Single ranked retrieval hit with provenance metadata."""

    chunk_id: str
    document_id: str
    source_filename: str
    source_type: str
    chunk_index: int
    content: str
    score: float
    semantic_score: float = 0.0
    keyword_score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class RagRetrieveRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1500)
    mode: Literal["hybrid", "semantic", "keyword"] = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)
    similarity_threshold: float = Field(default=0.15, ge=0.0, le=1.0)
    document_ids: list[str] | None = None
    source_types: list[str] | None = None


class RagRetrieveResponseData(BaseModel):
    query: str
    mode: str
    vector_backend: str
    total_candidates: int
    results: list[RetrievedChunkItem] = Field(default_factory=list)


class EnrichmentTargetRequest(BaseModel):
    """Optional public web research enrichment request for a company or dataset."""

    dataset_id: str | None = Field(default=None, max_length=120)
    company_name: str | None = Field(default=None, max_length=150)
    website_url: str | None = Field(default=None, max_length=500)
    max_companies: int = Field(default=5, ge=1, le=20)
    force_refresh: bool = False


class EnrichmentRecordItem(BaseModel):
    id: str
    dataset_id: str | None = None
    company_name: str
    enriched_data: dict[str, Any] = Field(default_factory=dict)
    source_urls: list[str] = Field(default_factory=list)
    source_titles: list[str] = Field(default_factory=list)
    verification_status: Literal["verified", "partial", "unavailable", "blocked"]
    confidence: float = 0.0
    cached: bool = False
    retrieved_at: datetime


class RagAssistantChatRequest(BaseModel):
    """Natural-language request for the RAG-powered AI Assistant."""

    message: str = Field(..., min_length=2, max_length=4000)
    dataset_id: str | None = Field(default=None, max_length=120)
    document_ids: list[str] | None = None
    include_web_research: bool = False
    generate_email_template: bool = False
    tone: Literal[
        "professional",
        "formal",
        "friendly",
        "casual",
        "persuasive",
        "apologetic",
        "confident",
        "polite",
    ] = "professional"
    language: Literal["English", "Hindi", "Hinglish", "Spanish", "French", "German"] = "English"
    body_format: EmailBodyType = EmailBodyType.TEXT
    top_k: int = Field(default=5, ge=1, le=15)


class RagAssistantDraftTemplate(BaseModel):
    subject_template: str
    body_template: str
    body_format: EmailBodyType
    used_placeholders: list[str] = Field(default_factory=list)


class RagAssistantChatResponseData(BaseModel):
    answer: str
    intent: str
    tools_used: list[str] = Field(default_factory=list)
    dataset_analysis: DatasetQueryResponseData | None = None
    retrieved_sources: list[RetrievedChunkItem] = Field(default_factory=list)
    enrichment_results: list[EnrichmentRecordItem] = Field(default_factory=list)
    email_template: RagAssistantDraftTemplate | None = None
    requires_confirmation: bool = False
    model: str | None = None
    grounded_context_chars: int = 0
