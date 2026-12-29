import {
  API_BASE_URL,
  ApiError,
  apiRequest,
  getActiveAccessToken,
} from "@/services/api";
import type { CampaignItem } from "@/types/campaign.types";
import type { EmailBodyType } from "@/types/email.types";
import type {
  DatasetQueryResult,
  DatasetRecipientPage,
  KnowledgeSourceItem,
  RagAssistantChatData,
  RagRetrieveResponseData,
  UploadedDatasetItem,
} from "@/types/rag.types";

async function uploadMultipart<T>(endpoint: string, file: File): Promise<T> {
  const token = getActiveAccessToken();
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    method: "POST",
    credentials: "include",
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    body: formData,
  });

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(
      payload?.message || payload?.detail || `Upload failed (${response.status})`,
      response.status,
      payload
    );
  }
  return payload as T;
}

export function uploadRagDataset(
  file: File
): Promise<{ success: boolean; message: string; data: UploadedDatasetItem }> {
  return uploadMultipart("/rag/datasets/upload", file);
}

export function listRagDatasets(): Promise<{
  success: boolean;
  data: UploadedDatasetItem[];
}> {
  return apiRequest("/rag/datasets");
}

export function updateRagDatasetMapping(
  datasetId: string,
  payload: {
    email_column: string;
    name_column?: string | null;
    company_column?: string | null;
    designation_column?: string | null;
    industry_column?: string | null;
    location_column?: string | null;
  }
): Promise<{ success: boolean; message: string; data: UploadedDatasetItem }> {
  return apiRequest(`/rag/datasets/${encodeURIComponent(datasetId)}/mapping`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function listRagDatasetRecipients(
  datasetId: string,
  params: {
    page?: number;
    limit?: number;
    industry?: string;
    designation?: string;
    location?: string;
    validation_status?: string;
    search?: string;
  } = {}
): Promise<{ success: boolean; data: DatasetRecipientPage }> {
  const q = new URLSearchParams();
  if (params.page) q.set("page", String(params.page));
  if (params.limit) q.set("limit", String(params.limit));
  if (params.industry) q.set("industry", params.industry);
  if (params.designation) q.set("designation", params.designation);
  if (params.location) q.set("location", params.location);
  if (params.validation_status && params.validation_status !== "all") {
    q.set("validation_status", params.validation_status);
  }
  if (params.search?.trim()) q.set("search", params.search.trim());
  const qs = q.toString();
  return apiRequest(
    `/rag/datasets/${encodeURIComponent(datasetId)}/recipients${qs ? `?${qs}` : ""}`
  );
}

export function queryRagDataset(
  datasetId: string,
  payload: {
    operation:
      | "summary"
      | "filter"
      | "group_by_industry"
      | "group_by_location"
      | "missing_emails"
      | "unique_companies";
    industry?: string;
    designation?: string;
    location?: string;
    company?: string;
  }
): Promise<{ success: boolean; data: DatasetQueryResult }> {
  return apiRequest(`/rag/datasets/${encodeURIComponent(datasetId)}/query`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteRagDataset(
  datasetId: string
): Promise<{ success: boolean; message: string }> {
  return apiRequest(`/rag/datasets/${encodeURIComponent(datasetId)}`, {
    method: "DELETE",
  });
}

export function createCampaignDraftFromDataset(
  datasetId: string,
  payload: {
    campaign_name: string;
    sender_account_id?: string | null;
    subject_template: string;
    body_template: string;
    body_format: EmailBodyType;
    industry?: string;
    designation?: string;
    location?: string;
  }
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(
    `/rag/datasets/${encodeURIComponent(datasetId)}/create-campaign`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function uploadKnowledgeDocument(file: File): Promise<{
  success: boolean;
  message: string;
  data: {
    document_id: string;
    source_filename: string;
    chunk_count: number;
    embedding_model: string;
    embedding_dim: number;
  };
}> {
  return uploadMultipart("/rag/knowledge/upload", file);
}

export function listKnowledgeSources(): Promise<{
  success: boolean;
  data: KnowledgeSourceItem[];
}> {
  return apiRequest("/rag/knowledge/sources");
}

export function deleteKnowledgeSource(
  documentId: string
): Promise<{ success: boolean; message: string; deleted_count: number }> {
  return apiRequest(
    `/rag/knowledge/sources/${encodeURIComponent(documentId)}`,
    { method: "DELETE" }
  );
}

export function retrieveKnowledge(payload: {
  query: string;
  mode?: "hybrid" | "semantic" | "keyword";
  top_k?: number;
  similarity_threshold?: number;
  document_ids?: string[];
}): Promise<{ success: boolean; data: RagRetrieveResponseData }> {
  return apiRequest("/rag/retrieve", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function sendRagAssistantChat(payload: {
  message: string;
  dataset_id?: string | null;
  document_ids?: string[];
  include_web_research?: boolean;
  generate_email_template?: boolean;
  tone?: string;
  language?: string;
  body_format?: EmailBodyType;
  top_k?: number;
}): Promise<{ success: boolean; data: RagAssistantChatData }> {
  return apiRequest("/rag/assistant/chat", {
    method: "POST",
    timeoutMs: 60000,
    body: JSON.stringify(payload),
  });
}
