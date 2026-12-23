import { useCallback, useEffect, useState } from "react";

import {
  getApplicationHealth,
  getDatabaseHealth,
} from "@/services/health.service";
import type { SystemHealthSnapshot } from "@/types/health";

export function useBackendHealth() {
  const [snapshot, setSnapshot] = useState<SystemHealthSnapshot>({
    backend: null,
    database: null,
    backendError: null,
    databaseError: null,
    isLoading: true,
    lastCheckedAt: null,
  });

  const refresh = useCallback(async () => {
    setSnapshot((prev) => ({ ...prev, isLoading: true }));

    const [backendResult, databaseResult] = await Promise.allSettled([
      getApplicationHealth(),
      getDatabaseHealth(),
    ]);

    const backend =
      backendResult.status === "fulfilled" ? backendResult.value : null;
    const backendError =
      backendResult.status === "rejected"
        ? backendResult.reason instanceof Error
          ? backendResult.reason.message
          : "Backend unavailable"
        : null;

    const database =
      databaseResult.status === "fulfilled" ? databaseResult.value : null;
    const databaseError =
      databaseResult.status === "rejected"
        ? databaseResult.reason instanceof Error
          ? databaseResult.reason.message
          : "Database check failed"
        : null;

    setSnapshot({
      backend,
      database,
      backendError,
      databaseError,
      isLoading: false,
      lastCheckedAt: new Date().toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      }),
    });
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { ...snapshot, refresh };
}
