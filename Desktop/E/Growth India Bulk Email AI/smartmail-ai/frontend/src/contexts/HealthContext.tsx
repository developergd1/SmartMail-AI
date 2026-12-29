import { createContext, useContext, type ReactNode } from "react";

import { useBackendHealth } from "@/hooks/useBackendHealth";
import type { SystemHealthSnapshot } from "@/types/health";

interface HealthContextValue extends SystemHealthSnapshot {
  refresh: () => Promise<void>;
}

const HealthContext = createContext<HealthContextValue | null>(null);

export function HealthProvider({ children }: { children: ReactNode }) {
  const health = useBackendHealth();

  return (
    <HealthContext.Provider value={health}>{children}</HealthContext.Provider>
  );
}

export function useHealthContext(): HealthContextValue {
  const context = useContext(HealthContext);
  if (!context) {
    throw new Error("useHealthContext must be used inside a HealthProvider");
  }
  return context;
}
