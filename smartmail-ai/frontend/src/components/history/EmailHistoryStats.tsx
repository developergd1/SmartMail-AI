import { AlertTriangle, FileEdit, Mail, Send } from "lucide-react";

import type {
  EmailHistoryQueryParams,
  EmailHistorySummaryCounts,
} from "@/types/emailHistory.types";

interface EmailHistoryStatsProps {
  counts: EmailHistorySummaryCounts | undefined;
  activeStatus: EmailHistoryQueryParams["status"];
  onSelectStatus: (status: EmailHistoryQueryParams["status"]) => void;
}

export function EmailHistoryStats({
  counts,
  activeStatus,
  onSelectStatus,
}: EmailHistoryStatsProps) {
  const cards: Array<{
    key: EmailHistoryQueryParams["status"];
    label: string;
    value: number;
    icon: typeof Mail;
  }> = [
    { key: "all", label: "Total Emails", value: counts?.total ?? 0, icon: Mail },
    { key: "sent", label: "Sent Emails", value: counts?.sent ?? 0, icon: Send },
    { key: "draft", label: "Drafts", value: counts?.draft ?? 0, icon: FileEdit },
    {
      key: "failed",
      label: "Failed Emails",
      value: counts?.failed ?? 0,
      icon: AlertTriangle,
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      {cards.map((card) => {
        const Icon = card.icon;
        const selected = activeStatus === card.key;
        return (
          <button
            key={card.key}
            type="button"
            onClick={() => onSelectStatus(card.key)}
            className={`border p-5 text-left transition-colors ${
              selected
                ? "border-[#6366F1] bg-[#6366F1]/10"
                : "border-white/10 bg-[#0F0F11] hover:border-white/25"
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[#D4D4D8]">
                {card.label}
              </span>
              <Icon className="h-4 w-4 text-[#6366F1]" />
            </div>
            <p className="mt-3 text-2xl font-medium text-white">{card.value}</p>
          </button>
        );
      })}
    </div>
  );
}
