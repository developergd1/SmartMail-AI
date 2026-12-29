export type AccountType = "super_admin" | "user";
export type AccountStatus = "active" | "suspended";
export type ApprovalStatus = "pending" | "approved" | "rejected";

export interface UserPublic {
  id: string;
  full_name: string;
  email: string;
  account_type: AccountType;
  workspace_id: string;
  company_name: string | null;
  status: AccountStatus;
  approval_status: ApprovalStatus;
  approval_requested_at?: string | null;
  approved_at?: string | null;
  approval_note?: string | null;
  created_at: string;
  last_login_at: string | null;
}

export interface WorkspacePublic {
  id: string;
  owner_user_id: string;
  workspace_name: string;
  status: AccountStatus;
  created_at: string;
}

export interface AuthResponse {
  access_token: string | null;
  token_type: string;
  expires_in: number | null;
  user: UserPublic;
  workspace: WorkspacePublic;
}

export interface RegisterPayload {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
  company_name?: string;
}

export interface LoginPayload {
  email: string;
  password: string;
  remember_me: boolean;
}

export interface ForgotPasswordPayload {
  email: string;
}

export interface ResetPasswordPayload {
  token: string;
  new_password: string;
  confirm_password: string;
}

export interface UserPreferences {
  email_notifications: boolean;
  send_confirmation_required: boolean;
  default_body_type: "html" | "text";
}

export interface UserProfile extends UserPublic {
  phone_number?: string | null;
  timezone?: string;
  preferences?: UserPreferences;
  approved_by?: string | null;
  updated_at: string;
}

export interface UserProfileUpdatePayload {
  full_name?: string;
  company_name?: string | null;
  phone_number?: string | null;
  timezone?: string;
  preferences?: UserPreferences;
}

export interface ChangePasswordPayload {
  current_password: string;
  new_password: string;
  confirm_password: string;
}

export type AdminUserRecord = UserProfile;

export interface AdminActivityItem {
  id: string;
  user_id?: string | null;
  user_full_name: string;
  user_email: string;
  workspace_id: string;
  activity_type: string;
  description: string;
  created_at: string;
}

export interface AdminActivityFeedResponse {
  items: AdminActivityItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminUserWorkspaceStats {
  emails_sent_count: number;
  drafts_count: number;
  documents_count: number;
  connected_accounts_count: number;
  ai_conversations_count: number;
  total_activities: number;
}

export interface AdminUserActivitySummaryResponse {
  user: AdminUserRecord;
  stats: AdminUserWorkspaceStats;
  items: AdminActivityItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface MessageResponse {
  message: string;
}
