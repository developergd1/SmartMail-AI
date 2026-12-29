import type { EmailBodyType } from "@/types/email.types";
import type { EmailProvider } from "@/types/emailAccount";

export type CampaignStatus =
  | "draft"
  | "validated"
  | "scheduled"
  | "queued"
  | "sending"
  | "paused"
  | "completed"
  | "completed_with_errors"
  | "failed"
  | "cancelled";

export type CampaignType = "marketing" | "transactional";

export type CampaignSendingMode = "individual" | "bcc_bulk";

export type CampaignRecipientValidationStatus =
  | "valid"
  | "invalid"
  | "duplicate"
  | "missing_email"
  | "suppressed";

export type CampaignRecipientStatus =
  | "pending"
  | "queued"
  | "processing"
  | "sending"
  | "sent"
  | "failed"
  | "bounced"
  | "skipped"
  | "suppressed";

export interface DetectedColumnMapping {
  email: string | null;
  name: string | null;
  company: string | null;
  designation: string | null;
}

export interface SpreadsheetImportData {
  import_id: string;
  filename: string;
  file_format: "csv" | "xlsx" | "xls";
  sheet_names: string[];
  selected_sheets: string[];
  headers: string[];
  detected_mapping: DetectedColumnMapping;
  mapping_uncertain: boolean;
  available_placeholders: string[];
  total_rows: number;
  sample_rows: Record<string, string>[];
}

export interface CampaignValidationWarning {
  code: string;
  severity: "warning" | "error";
  message: string;
}

export interface CampaignValidationSummary {
  total_rows: number;
  valid_emails: number;
  invalid_emails: number;
  duplicate_emails: number;
  missing_email: number;
  suppressed_emails: number;
  selected_count: number;
  unresolved_placeholders: string[];
  warnings: CampaignValidationWarning[];
  ready_to_send: boolean;
}

export interface CampaignItem {
  id: string;
  workspace_id: string;
  owner_user_id: string;
  campaign_name: string;
  sender_account_id: string | null;
  sender_email: string | null;
  sender_provider: EmailProvider | null;
  subject_template: string;
  body_template: string;
  body_format: EmailBodyType;
  attachment_ids: string[];
  campaign_type: CampaignType;
  sending_mode: CampaignSendingMode;
  unsubscribe_enabled: boolean;
  permission_confirmed: boolean;
  batch_size: number;
  rate_per_minute: number;
  status: CampaignStatus;
  available_placeholders: string[];
  total_recipients: number;
  valid_recipients: number;
  invalid_recipients: number;
  duplicate_recipients: number;
  missing_email_count: number;
  suppressed_count: number;
  selected_recipients: number;
  sent_count: number;
  failed_count: number;
  pending_count: number;
  bounced_count: number;
  skipped_count: number;
  progress_percentage: number;
  pause_reason: string | null;
  scheduled_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CampaignDashboardStats {
  total_campaigns: number;
  draft_campaigns: number;
  active_campaigns: number;
  completed_campaigns: number;
  failed_campaigns: number;
  total_recipients: number;
  total_sent: number;
  total_failed: number;
}

export interface CampaignRecipientItem {
  id: string;
  campaign_id: string;
  row_number: number;
  raw_email: string | null;
  normalized_email: string;
  name: string | null;
  company: string | null;
  designation: string | null;
  recipient_data: Record<string, string>;
  validation_status: CampaignRecipientValidationStatus;
  validation_reason: string | null;
  selected: boolean;
  status: CampaignRecipientStatus;
  delivery_status: string;
  attempt_count: number;
  provider_message_id: string | null;
  error_category: string | null;
  error_message: string | null;
  last_attempt_at: string | null;
  sent_at: string | null;
  personalized_subject: string | null;
  personalized_body_preview: string | null;
}

export interface CampaignRecipientPage {
  items: CampaignRecipientItem[];
  total: number;
  page: number;
  limit: number;
  total_pages: number;
}

export interface CampaignPreviewItem {
  recipient_id: string;
  recipient_email: string;
  recipient_name: string | null;
  rendered_subject: string;
  rendered_body: string;
  body_format: EmailBodyType;
  unresolved_placeholders: string[];
  missing_fields: string[];
}

export interface CampaignPreviewData {
  campaign_id: string;
  sending_mode?: CampaignSendingMode;
  total_valid_selected: number;
  index: number;
  recipient: CampaignPreviewItem | null;
  available_placeholders: string[];
  unresolved_placeholders: string[];
  warnings: CampaignValidationWarning[];
}

export interface CampaignJobSummary {
  job_id: string;
  campaign_id: string;
  status: string;
  processed_count: number;
  total_count: number;
  last_error: string | null;
  last_processed_at: string | null;
}

export interface CampaignAnalyticsData {
  campaign: CampaignItem;
  job: CampaignJobSummary | null;
  status_breakdown: Record<string, number>;
  error_breakdown: Record<string, number>;
}

export interface CampaignAIGenerateData {
  subject: string;
  body: string;
  alternative_subjects: string[];
  used_placeholders: string[];
  model: string;
}

export interface SuppressionEntryItem {
  id: string;
  email: string;
  reason: string;
  source: string;
  campaign_id: string | null;
  created_at: string;
}
