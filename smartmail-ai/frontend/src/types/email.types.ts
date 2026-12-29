import type { ValidatedAttachmentItem } from "@/types/document";
import type { EmailProvider } from "@/types/emailAccount";

export type EmailBodyType = "html" | "text";

export type EmailSendStatus = "draft" | "queued" | "sending" | "sent" | "failed";

export interface EmailSendRequest {
  email_account_id: string;
  to: string[];
  cc: string[];
  bcc: string[];
  subject: string;
  body: string;
  body_type: EmailBodyType;
  attachments: string[];
  send_individually?: boolean;
  idempotency_key?: string;
  draft_id?: string;
  scheduled_at?: string | null;
}

export interface EmailSendData {
  email_id: string;
  provider_message_id: string | null;
  email_account_id: string;
  provider: EmailProvider;
  status: EmailSendStatus;
  recipient_count: number;
  scheduled_at?: string | null;
  sent_at: string | null;
}

export interface EmailSendResponse {
  success: boolean;
  message: string;
  data: EmailSendData;
}

export interface EmailSendingStatusData {
  email_id: string;
  email_account_id: string;
  provider: EmailProvider;
  to: string[];
  cc: string[];
  bcc_count: number;
  subject: string;
  body_preview: string;
  attachment_ids: string[];
  provider_message_id: string | null;
  status: EmailSendStatus;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  scheduled_at?: string | null;
  sent_at: string | null;
}

export interface EmailSendingStatusResponse {
  success: boolean;
  data: EmailSendingStatusData;
}

export interface EmailHistoryListResponse {
  success: boolean;
  data: EmailSendingStatusData[];
}

export interface AiTransferredDraft {
  subject: string;
  body: string;
  body_type?: EmailBodyType;
  attachments?: ValidatedAttachmentItem[];
}

export type BulkEmailJobStatus =
  | "queued"
  | "processing"
  | "completed"
  | "partially_failed"
  | "failed";

export interface BulkEmailJobStatusData {
  job_id: string;
  email_account_id: string;
  provider: EmailProvider;
  subject: string;
  status: BulkEmailJobStatus;
  total_recipients: number;
  recipients_sent: number;
  recipients_failed: number;
  total_batches: number;
  batches_completed: number;
  batch_size: number;
  last_error: string | null;
  failed_recipients?: string[];
  created_at: string;
  scheduled_at?: string | null;
  completed_at: string | null;
}

export interface BulkEmailSendResponse {
  success: boolean;
  message: string;
  data: BulkEmailJobStatusData;
}
