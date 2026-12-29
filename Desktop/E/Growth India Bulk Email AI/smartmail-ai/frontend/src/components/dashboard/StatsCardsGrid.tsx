import type { ComponentType } from "react";
import { FileEdit, Inbox, MailCheck, RefreshCw, Send } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { DashboardStatistics, StatMetric } from "@/types/dashboard";

interface StatsCardsGridProps {
  statistics: DashboardStatistics | null;
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
}

interface StatCardConfig {
  key:
    | "total_emails_sent"
    | "total_emails_received"
    | "total_drafts"
    | "connected_accounts";
  label: string;
  icon: ComponentType<{ className?: string }>;
  unavailableHint: string;
}

const STAT_CARDS: StatCardConfig[] = [
  {
    key: "total_emails_sent",
    label: "Total Emails Sent",
    icon: Send,
    unavailableHint: "Available in Phase 7",
  },
  {
    key: "total_emails_received",
    label: "Emails Received",
    icon: Inbox,
    unavailableHint: "Available in Phase 4 / 8",
  },
  {
    key: "total_drafts",
    label: "Draft Emails",
    icon: FileEdit,
    unavailableHint: "Available in Phase 7",
  },
  {
    key: "connected_accounts",
    label: "Connected Email Accounts",
    icon: MailCheck,
    unavailableHint: "Active workspace count",
  },
];

function renderMetricValue(metric: StatMetric) {
  if (!metric.available || metric.value === null) {
    return (
      <span className="text-base font-light text-[#A1A1AA]">
        Not available yet
      </span>
    );
  }
  return (
    <span className="text-3xl font-light tracking-tight text-white">
      {metric.value}
    </span>
  );
}

export function StatsCardsGrid({
  statistics,
  isLoading,
  error,
  onRetry,
}: StatsCardsGridProps) {
  if (isLoading) {
    return (
      <section aria-label="Email statistics" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {STAT_CARDS.map((card) => (
          <div
            key={card.key}
            data-testid="stat-skeleton"
            className="border border-white/10 bg-[#0F0F11] p-5"
          >
            <div className="h-3 w-28 animate-pulse bg-white/10" />
            <div className="mt-5 h-8 w-20 animate-pulse bg-white/10" />
            <div className="mt-3 h-2.5 w-24 animate-pulse bg-white/[0.06]" />
          </div>
        ))}
      </section>
    );
  }

  if (error || !statistics) {
    return (
      <section aria-label="Email statistics">
        <Alert variant="error" className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <span>{error ?? "Unable to load workspace statistics."}</span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onRetry}
            className="shrink-0"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </Button>
        </Alert>
      </section>
    );
  }

  return (
    <section
      aria-label="Email statistics"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
    >
      {STAT_CARDS.map((card) => {
        const Icon = card.icon;
        const metric = statistics[card.key];
        return (
          <div
            key={card.key}
            className="border border-white/10 bg-[#0F0F11] p-5 transition-colors hover:border-white/20"
          >
            <div className="flex items-center justify-between gap-3">
              <span className="text-xs font-normal text-[#A1A1AA]">
                {card.label}
              </span>
              <Icon className="h-4 w-4 shrink-0 text-[#6366F1]" />
            </div>

            <div className="mt-4">{renderMetricValue(metric)}</div>

            <p className="mt-2 font-mono-light text-[10px] uppercase tracking-[0.14em] text-[#71717A]">
              {metric.available ? "Live Workspace Metric" : card.unavailableHint}
            </p>
          </div>
        );
      })}
    </section>
  );
}
