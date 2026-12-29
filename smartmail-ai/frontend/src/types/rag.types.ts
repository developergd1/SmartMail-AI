import type { EmailBodyType } from "@/types/email.types";

export interface DatasetColumnMapping {
  email: string | null;
  name: string | null;
  company: string | null;
  designation: string | null;
  industry: string | null;
  location: string | null;
}

export interface DatasetSummaryStats {
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  duplicate_rows: number;
  missing_email_rows: number;
  unique_companies: number;
  industries: Record<string, number>;
  locations: Record<string, number>;
  designations: Record<string, number>;
}

export interface UploadedDatasetItem {
  id: string;
  workspace_id: string;
  owner_user_id: string;
  filename: string;
  file_type: "csv" | "xlsx" | "xls";
  sheet_names: string[];
  selected_sheets: string[];
  headers: string[];
  column_mapping: DatasetColumnMapping;
  mapping_uncertain: boolean;
  available_placeholders: string[];
  processing_status: "ready" | "needs_mapping" | "failed";
  stats: DatasetSummaryStats;
  created_at: string;
  updated_at: string;
}

export interface DatasetRecipientItem {
  id: string;
  dataset_id: string;
  row_number: number;
  email: string | null;
  name: string | null;
  company: string | null;
  designation: string | null;
  industry: string | null;
  location: string | null;
  structured_data: Record<string, string>;
  validation_status: "valid" | "invalid" | "duplicate" | "missing_email";
  validation_reason: string | null;
}

export interface DatasetRecipientPage {
  items: DatasetRecipientItem[];
  total: number;
  page: number;
  limit: number;
  total_pages: number;
}

export interface DatasetQueryResult {
  dataset_id: string;
  operation: string;
  count: number;
  summary: Record<string, unknown>;
  groups: Record<string, number>;
  companies: string[];
  recipients: DatasetRecipientItem[];
}

export interface KnowledgeSourceItem {
  document_id: string;
  source_filename: string;
  source_type: "document" | "enrichment" | "dataset_summary";
  chunk_count: number;
  embedding_model: string;
  embedding_dim: number;
  created_at: string;
}

export interface RetrievedChunkItem {
  chunk_id: string;
  document_id: string;
  source_filename: string;
  source_type: string;
  chunk_index: number;
  content: string;
  score: number;
  semantic_score: number;
  keyword_score: number;
  metadata: Record<string, unknown>;
}

export interface RagRetrieveResponseData {
  query: string;
  mode: string;
  vector_backend: string;
  total_candidates: number;
  results: RetrievedChunkItem[];
}

export interface EnrichmentRecordItem {
  id: string;
  dataset_id: string | null;
  company_name: string;
  enriched_data: Record<string, unknown>;
  source_urls: string[];
  source_titles: string[];
  verification_status: "verified" | "partial" | "unavailable" | "blocked";
  confidence: number;
  cached: boolean;
  retrieved_at: string;
}

export interface RagAssistantDraftTemplate {
  subject_template: string;
  body_template: string;
  body_format: EmailBodyType;
  used_placeholders: string[];
}

export interface RagAssistantChatData {
  answer: string;
  intent: string;
  tools_used: string[];
  dataset_analysis: DatasetQueryResult | null;
  retrieved_sources: RetrievedChunkItem[];
  enrichment_results: EnrichmentRecordItem[];
  email_template: RagAssistantDraftTemplate | null;
  requires_confirmation: boolean;
  model: string | null;
  grounded_context_chars: number;
}
