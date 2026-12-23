import { apiRequest } from "@/services/api";
import type {
  ConnectedAccountsResponse,
  DashboardOverviewResponse,
  RecentActivityResponse,
} from "@/types/dashboard";

export function getDashboardOverview(): Promise<DashboardOverviewResponse> {
  return apiRequest<DashboardOverviewResponse>("/dashboard/overview", {
    method: "GET",
  });
}

export function getConnectedAccounts(): Promise<ConnectedAccountsResponse> {
  return apiRequest<ConnectedAccountsResponse>(
    "/dashboard/connected-accounts",
    { method: "GET" }
  );
}

export function getRecentActivity(
  limit = 10,
  offset = 0
): Promise<RecentActivityResponse> {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  }).toString();
  return apiRequest<RecentActivityResponse>(
    `/dashboard/recent-activity?${params}`,
    { method: "GET" }
  );
}
