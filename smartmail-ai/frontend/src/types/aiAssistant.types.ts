import type { EmailBodyType } from "@/types/email.types";

export type AiEmailTone =
  | "professional"
  | "formal"
  | "friendly"
  | "casual"
  | "persuasive"
  | "apologetic"
  | "confident"
  | "polite";

export type AiSupportedLanguage =
  | "English"
  | "Hindi"
  | "Hinglish"
  | "Spanish"
  | "French"
  | "German";

export interface AiGeneratePayload {
  prompt?: string;
  email_purpose?: string;
  recipient?: string;
  key_points?: string[];
  tone: AiEmailTone;
  language: AiSupportedLanguage;
  additional_instructions?: string;
  body_format: EmailBodyType;
  conversation_id?: string | null;
}

export interface AiRewritePayload {
  existing_email: string;
  improvement_instruction: string;
  tone: AiEmailTone;
  language: AiSupportedLanguage;
  subject?: string;
  body_format: EmailBodyType;
  conversation_id?: string | null;
}

export interface AiTonePayload {
  existing_email: string;
  target_tone: AiEmailTone;
  additional_instructions?: string;
  subject?: string;
  body_format: EmailBodyType;
  conversation_id?: string | null;
}

export interface AiLanguagePayload {
  existing_email: string;
  target_language: AiSupportedLanguage;
  additional_instructions?: string;
  subject?: string;
  body_format: EmailBodyType;
  conversation_id?: string | null;
}

export interface AiEmailDraftData {
  subject: string;
  body: string;
  body_type: EmailBodyType;
  tone: AiEmailTone;
  language: string;
  model: string;
  conversation_id?: string | null;
  message_id?: string | null;
}

export interface AiAssistantActionResponse {
  success: boolean;
  message: string;
  data: AiEmailDraftData;
}

export interface AiConversationTurn {
  message_id: string;
  role: "user" | "assistant";
  action: "generate" | "rewrite" | "tone" | "language";
  prompt_text: string;
  subject?: string | null;
  body?: string | null;
  body_type?: EmailBodyType | null;
  tone?: string | null;
  language?: string | null;
  created_at: string;
}

export interface AiConversationSummary {
  conversation_id: string;
  title: string;
  last_subject?: string | null;
  last_body_type: EmailBodyType;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface AiConversationDetail extends AiConversationSummary {
  messages: AiConversationTurn[];
}

export interface ExtractedRecipientItem {
  email: string;
  name?: string | null;
  company?: string | null;
  row_number: number;
  sheet_name?: string | null;
}

export interface ExcludedRecipientItem {
  raw_value: string;
  email?: string | null;
  name?: string | null;
  company?: string | null;
  row_number: number;
  sheet_name?: string | null;
  reason: string;
  first_seen_row?: number | null;
}

export interface AiRecipientExtractData {
  filename: string;
  file_format: "csv" | "xlsx" | "xls";
  total_rows: number;
  valid_count: number;
  duplicate_count: number;
  invalid_count: number;
  recipients: ExtractedRecipientItem[];
  duplicates?: ExcludedRecipientItem[];
  invalid_items?: ExcludedRecipientItem[];
  invalid_samples: string[];
}
