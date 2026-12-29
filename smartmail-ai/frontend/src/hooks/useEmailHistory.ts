import { useCallback, useEffect, useState } from "react";

import {
  checkEmailDeliveryStatus,
  deleteEmailHistoryRecord,
  getEmailHistoryDetail,
  listEmailHistoryRecords,
} from "@/services/emailHistory.service";
import type {
  EmailHistoryDetailItem,
  EmailHistoryPagination,
  EmailHistoryQueryParams,
} from "@/types/emailHistory.types";

const DEFAULT_QUERY: EmailHistoryQueryParams = {
  page: 1,
  limit: 10,
  search: "",
  status: "all",
  provider: "all",
  source: "all",
  emailAccountId: "",
  hasAttachments: "all",
  sortBy: "created_at",
  sortOrder: "desc",
};

export function useEmailHistory() {
  const [query, setQuery] = useState<EmailHistoryQueryParams>(DEFAULT_QUERY);
  const [data, setData] = useState<EmailHistoryPagination | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedDetail, setSelectedDetail] =
    useState<EmailHistoryDetailItem | null>(null);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [isMutating, setIsMutating] = useState(false);

  const fetchHistory = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await listEmailHistoryRecords(query);
      setData(res.data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load email history."
      );
    } finally {
      setIsLoading(false);
    }
  }, [query]);

  useEffect(() => {
    void fetchHistory();
  }, [fetchHistory]);

  const updateQuery = useCallback(
    (patch: Partial<EmailHistoryQueryParams>) => {
      setQuery((prev) => ({
        ...prev,
        ...patch,
        page: patch.page !== undefined ? patch.page : 1,
      }));
    },
    []
  );

  const openDetail = useCallback(async (emailId: string) => {
    setIsDetailLoading(true);
    setDetailError(null);
    try {
      const res = await getEmailHistoryDetail(emailId);
      setSelectedDetail(res.data);
    } catch (err) {
      setDetailError(
        err instanceof Error ? err.message : "Unable to load email details."
      );
    } finally {
      setIsDetailLoading(false);
    }
  }, []);

  const closeDetail = useCallback(() => {
    setSelectedDetail(null);
    setDetailError(null);
  }, []);

  const refreshDelivery = useCallback(async (emailId: string) => {
    setIsMutating(true);
    setDetailError(null);
    try {
      const res = await checkEmailDeliveryStatus(emailId);
      setSelectedDetail((prev) =>
        prev && prev.email_id === emailId ? res.data : prev
      );
      setData((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((item) =>
                item.email_id === emailId ? { ...item, delivery: res.data.delivery } : item
              ),
            }
          : prev
      );
    } catch (err) {
      setDetailError(
        err instanceof Error ? err.message : "Unable to check delivery status."
      );
    } finally {
      setIsMutating(false);
    }
  }, []);

  const deleteRecord = useCallback(
    async (emailId: string) => {
      setIsMutating(true);
      setDetailError(null);
      try {
        await deleteEmailHistoryRecord(emailId);
        setSelectedDetail(null);
        await fetchHistory();
      } catch (err) {
        setDetailError(
          err instanceof Error ? err.message : "Unable to delete email record."
        );
      } finally {
        setIsMutating(false);
      }
    },
    [fetchHistory]
  );

  return {
    query,
    data,
    isLoading,
    error,
    selectedDetail,
    isDetailLoading,
    detailError,
    isMutating,
    updateQuery,
    refresh: fetchHistory,
    openDetail,
    closeDetail,
    refreshDelivery,
    deleteRecord,
  };
}
