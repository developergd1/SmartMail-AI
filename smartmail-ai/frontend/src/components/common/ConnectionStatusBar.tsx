import { RefreshCw } from "lucide-react";

import { useHealthContext } from "@/contexts/HealthContext";
import { Button } from "@/components/ui/button";
import { cn } from "@/utils/cn";

interface ConnectionStatusBarProps {
  compact?: boolean;
}

export function ConnectionStatusBar({
  compact = false,
}: ConnectionStatusBarProps) {
  const {
    backend,
    database,
    backendError,
    databaseError,
    isLoading,
    lastCheckedAt,
    refresh,
  } = useHealthContext();

  const apiOnline = backend?.status === "ok" && !backendError;
  const dbOnline = database?.connected === true && !databaseError;

  return (
    <div
      className={cn(
        "border border-white/10 bg-[#0F0F11]",
        compact ? "px-4 py-3" : "p-5"
      )}
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <div className="flex items-center gap-2.5">
            <span
              className={cn(
                "h-2 w-2",
                isLoading
                  ? "bg-[#71717A] animate-pulse"
                  : apiOnline
                    ? "bg-emerald-400"
                    : "bg-rose-400"
              )}
              aria-hidden="true"
            />
            <span className="font-mono-light text-[11px] uppercase tracking-[0.14em] text-[#71717A]">
              FastAPI
            </span>
            <span className="font-mono-light text-xs text-white">
              {isLoading
                ? "Checking..."
                : apiOnline
                  ? "Online"
                  : backendError || "Unavailable"}
            </span>
          </div>

          <div className="hidden h-3 w-px bg-white/10 sm:block" />

          <div className="flex items-center gap-2.5">
            <span
              className={cn(
                "h-2 w-2",
                isLoading
                  ? "bg-[#71717A] animate-pulse"
                  : dbOnline
                    ? "bg-[#6366F1]"
                    : "bg-amber-400"
              )}
              aria-hidden="true"
            />
            <span className="font-mono-light text-[11px] uppercase tracking-[0.14em] text-[#71717A]">
              MongoDB
            </span>
            <span className="font-mono-light text-xs text-white">
              {isLoading
                ? "Checking..."
                : dbOnline
                  ? `Connected (${database?.database ?? "smartmail_ai"})`
                  : database?.message || databaseError || "Unreachable"}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-4">
          {lastCheckedAt && (
            <span className="font-mono-light text-[11px] text-[#71717A]">
              Checked {lastCheckedAt}
            </span>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void refresh()}
            disabled={isLoading}
            className="h-8 px-3 font-mono-light text-[11px] uppercase tracking-[0.12em]"
          >
            <RefreshCw
              className={cn("h-3 w-3", isLoading && "animate-spin")}
            />
            Verify
          </Button>
        </div>
      </div>
    </div>
  );
}
