import { useCallback, useEffect, useState } from "react";

import {
  listCampaigns,
  type ListCampaignsParams,
} from "@/services/campaign.service";
import type {
  CampaignDashboardStats,
  CampaignItem,
} from "@/types/campaign.types";

const EMPTY_STATS: CampaignDashboardStats = {
  total_campaigns: 0,
  draft_campaigns: 0,
  active_campaigns: 0,
  completed_campaigns: 0,
  failed_campaigns: 0,
  total_recipients: 0,
  total_sent: 0,
  total_failed: 0,
};

export function useCampaigns() {
  const [campaigns, setCampaigns] = useState<CampaignItem[]>([]);
  const [stats, setStats] = useState<CampaignDashboardStats>(EMPTY_STATS);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [filters, setFilters] = useState<ListCampaignsParams>({
    page: 1,
    limit: 10,
    sortBy: "created_at",
    sortOrder: "desc",
  });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (params: ListCampaignsParams) => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await listCampaigns(params);
      setCampaigns(res.data.items);
      setStats(res.data.stats);
      setTotal(res.data.total);
      setPage(res.data.page);
      setTotalPages(res.data.total_pages);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load bulk campaigns."
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(filters);
  }, [filters, load]);

  const updateFilters = useCallback((next: Partial<ListCampaignsParams>) => {
    setFilters((prev) => ({
      ...prev,
      ...next,
      page: next.page !== undefined ? next.page : 1,
    }));
  }, []);

  const refresh = useCallback(() => load(filters), [filters, load]);

  return {
    campaigns,
    stats,
    total,
    page,
    totalPages,
    filters,
    isLoading,
    error,
    updateFilters,
    refresh,
  };
}
