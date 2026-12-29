import { useCallback, useEffect, useRef, useState } from "react";

import {
  getConnectedAccounts,
  getDashboardOverview,
  getRecentActivity,
} from "@/services/dashboard.service";
import type {
  ConnectedAccountItem,
  DashboardStatistics,
  RecentActivityData,
} from "@/types/dashboard";

const ACTIVITY_PAGE_SIZE = 10;

interface SectionState<T> {
  data: T | null;
  isLoading: boolean;
  error: string | null;
}

export function useDashboardData() {
  const isMountedRef = useRef(true);

  const [overview, setOverview] = useState<SectionState<DashboardStatistics>>({
    data: null,
    isLoading: true,
    error: null,
  });

  const [accounts, setAccounts] = useState<
    SectionState<ConnectedAccountItem[]>
  >({
    data: null,
    isLoading: true,
    error: null,
  });

  const [activity, setActivity] = useState<SectionState<RecentActivityData>>({
    data: null,
    isLoading: true,
    error: null,
  });

  const fetchOverview = useCallback(async () => {
    setOverview((prev) => ({ ...prev, isLoading: true, error: null }));
    try {
      const res = await getDashboardOverview();
      if (!isMountedRef.current) return;
      setOverview({
        data: res.data.statistics,
        isLoading: false,
        error: null,
      });
    } catch (err) {
      if (!isMountedRef.current) return;
      setOverview({
        data: null,
        isLoading: false,
        error:
          err instanceof Error
            ? err.message
            : "Failed to load dashboard statistics.",
      });
    }
  }, []);

  const fetchAccounts = useCallback(async () => {
    setAccounts((prev) => ({ ...prev, isLoading: true, error: null }));
    try {
      const res = await getConnectedAccounts();
      if (!isMountedRef.current) return;
      setAccounts({
        data: res.data,
        isLoading: false,
        error: null,
      });
    } catch (err) {
      if (!isMountedRef.current) return;
      setAccounts({
        data: null,
        isLoading: false,
        error:
          err instanceof Error
            ? err.message
            : "Failed to load connected email accounts.",
      });
    }
  }, []);

  const fetchActivity = useCallback(async (offset = 0) => {
    setActivity((prev) => ({ ...prev, isLoading: true, error: null }));
    try {
      const res = await getRecentActivity(ACTIVITY_PAGE_SIZE, offset);
      if (!isMountedRef.current) return;
      setActivity({
        data: res.data,
        isLoading: false,
        error: null,
      });
    } catch (err) {
      if (!isMountedRef.current) return;
      setActivity({
        data: null,
        isLoading: false,
        error:
          err instanceof Error
            ? err.message
            : "Failed to load recent activity.",
      });
    }
  }, []);

  const refreshAll = useCallback(async () => {
    await Promise.allSettled([
      fetchOverview(),
      fetchAccounts(),
      fetchActivity(0),
    ]);
  }, [fetchOverview, fetchAccounts, fetchActivity]);

  useEffect(() => {
    isMountedRef.current = true;
    void refreshAll();
    return () => {
      isMountedRef.current = false;
    };
  }, [refreshAll]);

  return {
    overview,
    accounts,
    activity,
    refreshOverview: fetchOverview,
    refreshAccounts: fetchAccounts,
    fetchActivityPage: fetchActivity,
    refreshAll,
  };
}
