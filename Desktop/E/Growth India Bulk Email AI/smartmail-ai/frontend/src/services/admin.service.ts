import { apiRequest } from "@/services/api";
import type { AccountStatus, AdminUserRecord } from "@/types/auth";

export function listPlatformUsers(): Promise<AdminUserRecord[]> {
  return apiRequest<AdminUserRecord[]>("/admin/users", { method: "GET" });
}

export function getPlatformUser(userId: string): Promise<AdminUserRecord> {
  return apiRequest<AdminUserRecord>(
    `/admin/users/${encodeURIComponent(userId)}`,
    {
      method: "GET",
    }
  );
}

export function updatePlatformUserStatus(
  userId: string,
  status: AccountStatus
): Promise<AdminUserRecord> {
  return apiRequest<AdminUserRecord>(
    `/admin/users/${encodeURIComponent(userId)}/status`,
    {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }
  );
}
