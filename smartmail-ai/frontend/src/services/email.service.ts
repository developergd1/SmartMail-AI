import { apiRequest } from "@/services/api";
import type {
  BulkEmailSendResponse,
  EmailHistoryListResponse,
  EmailSendRequest,
  EmailSendResponse,
  EmailSendingStatusResponse,
} from "@/types/email.types";

export function sendEmail(payload: EmailSendRequest): Promise<EmailSendResponse> {
  return apiRequest<EmailSendResponse>("/emails/send", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 30000,
  });
}

export function sendBulkEmail(
  payload: EmailSendRequest
): Promise<BulkEmailSendResponse> {
  return apiRequest<BulkEmailSendResponse>("/emails/send-bulk", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 60000,
  });
}

export function getBulkEmailStatus(
  jobId: string
): Promise<BulkEmailSendResponse> {
  return apiRequest<BulkEmailSendResponse>(
    `/emails/bulk-status/${encodeURIComponent(jobId)}`,
    { method: "GET" }
  );
}

export function getSendingStatus(
  emailId: string
): Promise<EmailSendingStatusResponse> {
  return apiRequest<EmailSendingStatusResponse>(
    `/emails/sending-status/${encodeURIComponent(emailId)}`,
    { method: "GET" }
  );
}

export function listEmailHistory(
  limit = 20
): Promise<EmailHistoryListResponse> {
  return apiRequest<EmailHistoryListResponse>(
    `/emails/history?limit=${encodeURIComponent(String(limit))}`,
    { method: "GET" }
  );
}

export function cancelScheduledEmail(
  emailId: string
): Promise<EmailSendingStatusResponse> {
  return apiRequest<EmailSendingStatusResponse>(
    `/emails/cancel-scheduled/${encodeURIComponent(emailId)}`,
    { method: "POST" }
  );
}
