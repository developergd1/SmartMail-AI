export type EmailProvider = "gmail" | "outlook" | "smtp";

export type EmailAccountStatus =
  | "connected"
  | "disconnected"
  | "expired"
  | "reconnect_required"
  | "connection_failed";

export type SmtpEncryptionType = "ssl_tls" | "starttls";

export interface OAuthConnectResponse {
  provider: EmailProvider;
  authorization_url: string;
}

export interface SmtpTestPayload {
  display_name?: string;
  email_address: string;
  smtp_host: string;
  smtp_port: number;
  smtp_username: string;
  smtp_password: string;
  smtp_encryption: SmtpEncryptionType;
}

export interface SmtpConnectPayload extends SmtpTestPayload {
  display_name: string;
}

export interface SmtpTestResponse {
  success: boolean;
  message: string;
  smtp_host: string;
  smtp_port: number;
  smtp_encryption: SmtpEncryptionType;
}

export interface EmailAccount {
  id: string;
  workspace_id: string;
  owner_user_id: string;
  provider: EmailProvider;
  email_address: string;
  display_name: string;
  account_status: EmailAccountStatus;
  is_default?: boolean;
  scopes: string[];
  smtp_host: string | null;
  smtp_port: number | null;
  smtp_encryption: SmtpEncryptionType | null;
  smtp_username: string | null;
  connected_at: string | null;
  last_validated_at: string | null;
  last_error_code: string | null;
  created_at: string;
  updated_at: string;
}

export interface EmailAccountListResponse {
  success: boolean;
  data: EmailAccount[];
}

export interface EmailAccountActionResponse {
  success: boolean;
  message: string;
  data: EmailAccount;
}
