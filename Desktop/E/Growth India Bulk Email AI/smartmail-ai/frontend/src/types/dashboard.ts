export interface StatMetric {
  value: number | null;
  available: boolean;
}

export interface DashboardStatistics {
  total_emails_sent: StatMetric;
  total_emails_received: StatMetric;
  total_drafts: StatMetric;
  connected_accounts: StatMetric;
  stored_documents?: StatMetric;
}

export interface DashboardOverviewData {
  workspace_id: string;
  statistics: DashboardStatistics;
}

export interface DashboardOverviewResponse {
  success: boolean;
  data: DashboardOverviewData;
}

export interface ConnectedAccountItem {
  id: string;
  provider: string;
  email_address: string;
  display_name: string;
  connection_status: string;
}

export interface ConnectedAccountsResponse {
  success: boolean;
  data: ConnectedAccountItem[];
}

export interface ActivityItem {
  id: string;
  activity_type: string;
  description: string;
  created_at: string;
}

export interface RecentActivityData {
  items: ActivityItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface RecentActivityResponse {
  success: boolean;
  data: RecentActivityData;
}
