export type AccountType = "super_admin" | "user";
export type AccountStatus = "active" | "suspended";

export interface UserPublic {
  id: string;
  full_name: string;
  email: string;
  account_type: AccountType;
  workspace_id: string;
  company_name: string | null;
  status: AccountStatus;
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

export interface UserProfile extends UserPublic {
  updated_at: string;
}

export interface UserProfileUpdatePayload {
  full_name?: string;
  company_name?: string | null;
}

export interface ChangePasswordPayload {
  current_password: string;
  new_password: string;
  confirm_password: string;
}

export type AdminUserRecord = UserProfile;

export interface MessageResponse {
  message: string;
}
