import { apiRequest } from "@/services/api";
import type {
  AccountStatus,
  AdminActivityFeedResponse,
  AdminUserActivitySummaryResponse,
  AdminUserRecord,
  ApprovalStatus,
} from "@/types/auth";

export function listPlatformUsers(
  approvalStatus?: ApprovalStatus
): Promise<AdminUserRecord[]> {
  const query = approvalStatus
    ? `?approval_status=${encodeURIComponent(approvalStatus)}`
    : "";
  return apiRequest<AdminUserRecord[]>(`/admin/users${query}`, {
    method: "GET",
  });
}

export function listPendingApprovals(): Promise<AdminUserRecord[]> {
  return apiRequest<AdminUserRecord[]>("/admin/approvals", { method: "GET" });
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

export function updatePlatformUserApproval(
  userId: string,
  approvalStatus: ApprovalStatus,
  note?: string
): Promise<AdminUserRecord> {
  return apiRequest<AdminUserRecord>(
    `/admin/users/${encodeURIComponent(userId)}/approval`,
    {
      method: "PATCH",
      body: JSON.stringify({
        approval_status: approvalStatus,
        note: note?.trim() || undefined,
      }),
    }
  );
}

export function listPlatformActivity(params?: {
  user_id?: string;
  activity_type?: string;
  limit?: number;
  offset?: number;
}): Promise<AdminActivityFeedResponse> {
  const search = new URLSearchParams();
  if (params?.user_id) search.set("user_id", params.user_id);
  if (params?.activity_type) search.set("activity_type", params.activity_type);
  if (params?.limit) search.set("limit", String(params.limit));
  if (params?.offset) search.set("offset", String(params.offset));
  const qs = search.toString();
  return apiRequest<AdminActivityFeedResponse>(
    `/admin/activity${qs ? `?${qs}` : ""}`,
    { method: "GET" }
  );
}

export function getPlatformUserActivity(
  userId: string,
  params?: { limit?: number; offset?: number }
): Promise<AdminUserActivitySummaryResponse> {
  const search = new URLSearchParams();
  if (params?.limit) search.set("limit", String(params.limit));
  if (params?.offset) search.set("offset", String(params.offset));
  const qs = search.toString();
  return apiRequest<AdminUserActivitySummaryResponse>(
    `/admin/users/${encodeURIComponent(userId)}/activity${qs ? `?${qs}` : ""}`,
    { method: "GET" }
  );
}
