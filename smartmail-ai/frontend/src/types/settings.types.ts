import type { AccountStatus } from "@/types/auth";

export interface WorkspaceProfile {
  id: string;
  owner_user_id: string;
  workspace_name: string;
  company_name: string | null;
  industry: string | null;
  website: string | null;
  business_phone: string | null;
  business_address: string | null;
  country: string | null;
  timezone: string;
  status: AccountStatus;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceProfileUpdatePayload {
  workspace_name?: string;
  company_name?: string | null;
  industry?: string | null;
  website?: string | null;
  business_phone?: string | null;
  business_address?: string | null;
  country?: string | null;
  timezone?: string;
}

export interface AccountDeletePayload {
  current_password: string;
  confirmation_text: "DELETE";
}
