import {
  API_BASE_URL,
  ApiError,
  apiRequest,
  getActiveAccessToken,
} from "@/services/api";
import type {
  CampaignAIGenerateData,
  CampaignAnalyticsData,
  CampaignDashboardStats,
  CampaignItem,
  CampaignPreviewData,
  CampaignRecipientItem,
  CampaignRecipientPage,
  CampaignSendingMode,
  CampaignType,
  CampaignValidationSummary,
  SpreadsheetImportData,
  SuppressionEntryItem,
} from "@/types/campaign.types";
import type { EmailBodyType } from "@/types/email.types";

export interface ListCampaignsParams {
  page?: number;
  limit?: number;
  search?: string;
  status?: string;
  dateFrom?: string;
  dateTo?: string;
  sortBy?: "created_at" | "updated_at" | "campaign_name" | "status" | "total_recipients";
  sortOrder?: "asc" | "desc";
}

export interface CampaignCreatePayload {
  campaign_name: string;
  sender_account_id?: string | null;
  subject_template?: string;
  body_template?: string;
  body_format?: EmailBodyType;
  attachment_ids?: string[];
  campaign_type?: CampaignType;
  sending_mode?: CampaignSendingMode;
  unsubscribe_enabled?: boolean;
  batch_size?: number;
  rate_per_minute?: number;
  scheduled_at?: string | null;
  permission_confirmed?: boolean;
}

export async function uploadRecipientSpreadsheet(
  file: File
): Promise<{ success: boolean; message: string; data: SpreadsheetImportData }> {
  const token = getActiveAccessToken();
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE_URL}/campaigns/import`, {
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
  return payload as { success: boolean; message: string; data: SpreadsheetImportData };
}

export function switchImportWorksheets(
  importId: string,
  selectedSheets: string[]
): Promise<{ success: boolean; message: string; data: SpreadsheetImportData }> {
  return apiRequest("/campaigns/import/sheets", {
    method: "POST",
    body: JSON.stringify({
      import_id: importId,
      selected_sheets: selectedSheets,
    }),
  });
}

export function listCampaigns(params: ListCampaignsParams = {}): Promise<{
  success: boolean;
  data: {
    items: CampaignItem[];
    total: number;
    page: number;
    limit: number;
    total_pages: number;
    stats: CampaignDashboardStats;
  };
}> {
  const q = new URLSearchParams();
  if (params.page) q.set("page", String(params.page));
  if (params.limit) q.set("limit", String(params.limit));
  if (params.search?.trim()) q.set("search", params.search.trim());
  if (params.status && params.status !== "all") q.set("status", params.status);
  if (params.dateFrom) q.set("date_from", params.dateFrom);
  if (params.dateTo) q.set("date_to", params.dateTo);
  if (params.sortBy) q.set("sort_by", params.sortBy);
  if (params.sortOrder) q.set("sort_order", params.sortOrder);
  const qs = q.toString();
  return apiRequest(`/campaigns${qs ? `?${qs}` : ""}`);
}

export function createCampaign(
  payload: CampaignCreatePayload
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest("/campaigns", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getCampaign(
  campaignId: string
): Promise<{ success: boolean; data: CampaignItem }> {
  return apiRequest(`/campaigns/${encodeURIComponent(campaignId)}`);
}

export function updateCampaign(
  campaignId: string,
  payload: Partial<CampaignCreatePayload>
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(`/campaigns/${encodeURIComponent(campaignId)}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteCampaignDraft(
  campaignId: string
): Promise<{ success: boolean; message: string }> {
  return apiRequest(`/campaigns/${encodeURIComponent(campaignId)}`, {
    method: "DELETE",
  });
}

export function duplicateCampaign(
  campaignId: string
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(`/campaigns/${encodeURIComponent(campaignId)}/duplicate`, {
    method: "POST",
  });
}

export function importRecipientsIntoCampaign(
  campaignId: string,
  payload: {
    import_id: string;
    selected_sheets: string[];
    email_column: string;
    name_column?: string | null;
    company_column?: string | null;
    designation_column?: string | null;
    exclude_duplicates: boolean;
    replace_existing?: boolean;
  }
): Promise<{
  success: boolean;
  message: string;
  data: { campaign: CampaignItem; validation: CampaignValidationSummary };
}> {
  return apiRequest(
    `/campaigns/${encodeURIComponent(campaignId)}/import-recipients`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function listCampaignRecipients(
  campaignId: string,
  params: {
    page?: number;
    limit?: number;
    search?: string;
    validation_status?: string;
    status?: string;
    sort_by?: string;
    sort_order?: "asc" | "desc";
  } = {}
): Promise<{ success: boolean; data: CampaignRecipientPage }> {
  const q = new URLSearchParams();
  if (params.page) q.set("page", String(params.page));
  if (params.limit) q.set("limit", String(params.limit));
  if (params.search?.trim()) q.set("search", params.search.trim());
  if (params.validation_status && params.validation_status !== "all") {
    q.set("validation_status", params.validation_status);
  }
  if (params.status && params.status !== "all") {
    q.set("status", params.status);
  }
  if (params.sort_by) q.set("sort_by", params.sort_by);
  if (params.sort_order) q.set("sort_order", params.sort_order);
  const qs = q.toString();
  return apiRequest(
    `/campaigns/${encodeURIComponent(campaignId)}/recipients${qs ? `?${qs}` : ""}`
  );
}

export function addManualCampaignRecipient(
  campaignId: string,
  payload: {
    email: string;
    name?: string | null;
    company?: string | null;
    designation?: string | null;
  }
): Promise<CampaignRecipientItem> {
  return apiRequest(
    `/campaigns/${encodeURIComponent(campaignId)}/recipients`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function bulkCampaignRecipientAction(
  campaignId: string,
  recipientIds: string[],
  action: "select" | "deselect" | "remove"
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(
    `/campaigns/${encodeURIComponent(campaignId)}/recipients/bulk-action`,
    {
      method: "POST",
      body: JSON.stringify({ recipient_ids: recipientIds, action }),
    }
  );
}

export function validateCampaign(
  campaignId: string
): Promise<{ success: boolean; data: CampaignValidationSummary }> {
  return apiRequest(`/campaigns/${encodeURIComponent(campaignId)}/validate`, {
    method: "POST",
  });
}

export function previewCampaignEmail(
  campaignId: string,
  index = 0
): Promise<{ success: boolean; data: CampaignPreviewData }> {
  return apiRequest(
    `/campaigns/${encodeURIComponent(campaignId)}/preview?index=${index}`
  );
}

export function confirmAndSendCampaign(
  campaignId: string,
  payload: {
    confirmed: true;
    permission_confirmed: true;
    scheduled_at?: string | null;
  }
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(`/campaigns/${encodeURIComponent(campaignId)}/send`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function pauseCampaign(
  campaignId: string
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(`/campaigns/${encodeURIComponent(campaignId)}/pause`, {
    method: "POST",
  });
}

export function resumeCampaign(
  campaignId: string
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(`/campaigns/${encodeURIComponent(campaignId)}/resume`, {
    method: "POST",
  });
}

export function cancelCampaign(
  campaignId: string
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(`/campaigns/${encodeURIComponent(campaignId)}/cancel`, {
    method: "POST",
  });
}

export function retryFailedCampaignRecipients(
  campaignId: string
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(
    `/campaigns/${encodeURIComponent(campaignId)}/retry-failed`,
    {
      method: "POST",
    }
  );
}

export function retrySingleCampaignRecipient(
  campaignId: string,
  recipientId: string
): Promise<{ success: boolean; message: string; data: CampaignItem }> {
  return apiRequest(
    `/campaigns/${encodeURIComponent(campaignId)}/recipients/${encodeURIComponent(recipientId)}/retry`,
    {
      method: "POST",
    }
  );
}

export function getCampaignAnalytics(
  campaignId: string
): Promise<{ success: boolean; data: CampaignAnalyticsData }> {
  return apiRequest(
    `/campaigns/${encodeURIComponent(campaignId)}/analytics`
  );
}

export function generateAICampaignTemplate(payload: {
  campaign_purpose: string;
  target_audience: string;
  product_or_service?: string;
  key_points?: string[];
  tone: string;
  language: string;
  call_to_action?: string;
  available_placeholders?: string[];
}): Promise<{ success: boolean; data: CampaignAIGenerateData }> {
  return apiRequest("/campaigns/ai/generate-template", {
    method: "POST",
    timeoutMs: 45000,
    body: JSON.stringify(payload),
  });
}

export async function downloadCampaignCsv(
  campaignId: string,
  mode: "all" | "clean" | "invalid"
): Promise<{ filename: string; content: string }> {
  const token = getActiveAccessToken();
  const res = await fetch(
    `${API_BASE_URL}/campaigns/${encodeURIComponent(campaignId)}/export?mode=${mode}`,
    {
      method: "GET",
      credentials: "include",
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    }
  );
  if (!res.ok) {
    throw new ApiError(`Export failed (${res.status})`, res.status);
  }
  const content = await res.text();
  return { filename: `campaign-${mode}-recipients.csv`, content };
}

export function listWorkspaceSuppressions(): Promise<{
  success: boolean;
  data: SuppressionEntryItem[];
}> {
  return apiRequest("/campaigns/suppressions");
}

export function addWorkspaceSuppression(
  email: string,
  reason = "manual"
): Promise<SuppressionEntryItem> {
  return apiRequest("/campaigns/suppressions", {
    method: "POST",
    body: JSON.stringify({ email, reason }),
  });
}

export function deleteWorkspaceSuppression(
  suppressionId: string
): Promise<{ success: boolean; message: string }> {
  return apiRequest(
    `/campaigns/suppressions/${encodeURIComponent(suppressionId)}`,
    { method: "DELETE" }
  );
}
