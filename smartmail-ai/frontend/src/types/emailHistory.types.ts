import type { EmailBodyType, EmailSendStatus } from "@/types/email.types";
import type { EmailProvider } from "@/types/emailAccount";

export type DeliveryStatus =
  | "unknown"
  | "accepted"
  | "delivered"
  | "bounced"
  | "failed";

export interface EmailAttachmentDetail {
  document_id: string;
  filename: string;
  mime_type: string;
  size: number;
  storage_provider: string;
}

export interface EmailDeliveryInfo {
  status: DeliveryStatus;
  last_checked_at: string | null;
  delivered_at: string | null;
  bounced_at: string | null;
  failure_reason: string | null;
}

export interface EmailHistorySummaryCounts {
  total: number;
  sent: number;
  draft: number;
  failed: number;
  sending: number;
}

export interface EmailHistoryListItem {
  email_id: string;
  email_account_id: string | null;
  provider: EmailProvider | null;
  sender_email: string | null;
  sender_display_name: string | null;
  to: string[];
  cc: string[];
  bcc_count: number;
  subject: string;
  body_preview: string;
  body_type: EmailBodyType;
  attachment_count: number;
  attachments: EmailAttachmentDetail[];
  provider_message_id: string | null;
  status: EmailSendStatus;
  delivery: EmailDeliveryInfo;
  source?: string;
  campaign_id?: string | null;
  campaign_name?: string | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  sent_at: string | null;
}

export interface EmailHistoryDetailItem extends EmailHistoryListItem {
  body_content: string;
  bcc: string[] | null;
}

export interface EmailHistoryPagination {
  items: EmailHistoryListItem[];
  total: number;
  page: number;
  limit: number;
  total_pages: number;
  counts: EmailHistorySummaryCounts;
}

export interface EmailHistoryListResponse {
  success: boolean;
  data: EmailHistoryPagination;
}

export interface EmailHistoryDetailResponse {
  success: boolean;
  data: EmailHistoryDetailItem;
}

export interface EmailHistoryDeleteResponse {
  success: boolean;
  message: string;
}

export interface DraftSavePayload {
  email_account_id?: string | null;
  to: string[];
  cc: string[];
  bcc: string[];
  subject: string;
  body: string;
  body_type: EmailBodyType;
  attachments: string[];
}

export interface DraftSaveResponse {
  success: boolean;
  message: string;
  data: EmailHistoryDetailItem;
}

export interface EmailHistoryQueryParams {
  page: number;
  limit: number;
  search: string;
  status: "all" | "sent" | "draft" | "failed" | "sending";
  provider: "all" | EmailProvider;
  source?: "all" | "compose" | "campaign";
  emailAccountId: string;
  hasAttachments: "all" | "yes" | "no";
  sortBy: "created_at" | "sent_at" | "updated_at" | "subject" | "status";
  sortOrder: "asc" | "desc";
}
