import { apiRequest } from "@/services/api";
import type {
  DraftSavePayload,
  DraftSaveResponse,
  EmailHistoryDeleteResponse,
  EmailHistoryDetailResponse,
  EmailHistoryListResponse,
  EmailHistoryQueryParams,
} from "@/types/emailHistory.types";

export function listEmailHistoryRecords(
  params: EmailHistoryQueryParams
): Promise<EmailHistoryListResponse> {
  const qs = new URLSearchParams();
  qs.set("page", String(params.page));
  qs.set("limit", String(params.limit));
  if (params.search.trim()) qs.set("search", params.search.trim());
  if (params.status !== "all") qs.set("status", params.status);
  if (params.provider !== "all") qs.set("provider", params.provider);
  if (params.source && params.source !== "all") qs.set("source", params.source);
  if (params.emailAccountId) qs.set("email_account_id", params.emailAccountId);
  if (params.hasAttachments === "yes") qs.set("has_attachments", "true");
  if (params.hasAttachments === "no") qs.set("has_attachments", "false");
  qs.set("sort_by", params.sortBy);
  qs.set("sort_order", params.sortOrder);

  return apiRequest<EmailHistoryListResponse>(
    `/email-history?${qs.toString()}`,
    { method: "GET" }
  );
}

export function getEmailHistoryDetail(
  emailId: string
): Promise<EmailHistoryDetailResponse> {
  return apiRequest<EmailHistoryDetailResponse>(
    `/email-history/${encodeURIComponent(emailId)}`,
    { method: "GET" }
  );
}

export function checkEmailDeliveryStatus(
  emailId: string
): Promise<EmailHistoryDetailResponse> {
  return apiRequest<EmailHistoryDetailResponse>(
    `/email-history/${encodeURIComponent(emailId)}/check-delivery`,
    { method: "POST" }
  );
}

export function createEmailDraft(
  payload: DraftSavePayload
): Promise<DraftSaveResponse> {
  return apiRequest<DraftSaveResponse>("/email-history/drafts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateEmailDraft(
  emailId: string,
  payload: DraftSavePayload
): Promise<DraftSaveResponse> {
  return apiRequest<DraftSaveResponse>(
    `/email-history/drafts/${encodeURIComponent(emailId)}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}

export function deleteEmailHistoryRecord(
  emailId: string
): Promise<EmailHistoryDeleteResponse> {
  return apiRequest<EmailHistoryDeleteResponse>(
    `/email-history/${encodeURIComponent(emailId)}`,
    { method: "DELETE" }
  );
}
