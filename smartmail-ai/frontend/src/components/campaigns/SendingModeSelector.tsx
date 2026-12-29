import { ShieldCheck, Users } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { CampaignSendingMode } from "@/types/campaign.types";

interface SendingModeSelectorProps {
  value: CampaignSendingMode;
  onChange: (mode: CampaignSendingMode) => void;
  disabled?: boolean;
}

export function SendingModeSelector({
  value,
  onChange,
  disabled = false,
}: SendingModeSelectorProps) {
  const options: Array<{
    mode: CampaignSendingMode;
    title: string;
    badge?: string;
    description: string;
    icon: typeof ShieldCheck;
  }> = [
    {
      mode: "individual",
      title: "Individual Bulk Sending",
      badge: "Recommended",
      description:
        "Sends a separate private 1-to-1 email per recipient (To: single recipient, empty CC/BCC) with full {{placeholder}} personalization and per-recipient tracking.",
      icon: ShieldCheck,
    },
    {
      mode: "bcc_bulk",
      title: "BCC Bulk Sending",
      description:
        "Combines recipients into BCC batches for unpersonalized announcements. Does not support per-recipient {{placeholder}} personalization.",
      icon: Users,
    },
  ];

  return (
    <div className="space-y-2">
      <p className="text-xs font-medium text-[#E4E4E7]">Sending Mode</p>
      <div
        role="radiogroup"
        aria-label="Campaign sending mode"
        className="grid grid-cols-1 gap-3 sm:grid-cols-2"
      >
        {options.map((opt) => {
          const Icon = opt.icon;
          const active = value === opt.mode;
          return (
            <button
              key={opt.mode}
              type="button"
              role="radio"
              aria-checked={active}
              disabled={disabled}
              onClick={() => onChange(opt.mode)}
              className={`border p-3.5 text-left transition-colors ${
                active
                  ? "border-[#6366F1] bg-[#6366F1]/10"
                  : "border-white/10 bg-[#0A0A0A] hover:border-white/25"
              } ${disabled ? "cursor-not-allowed opacity-60" : ""}`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-xs font-medium text-white">
                  <Icon
                    className={`h-4 w-4 ${
                      active ? "text-[#6366F1]" : "text-[#A1A1AA]"
                    }`}
                  />
                  {opt.title}
                </span>
                {opt.badge && (
                  <Badge variant={active ? "accent" : "neutral"}>
                    {opt.badge}
                  </Badge>
                )}
              </div>
              <p className="mt-1.5 text-[11px] font-light leading-relaxed text-[#A1A1AA]">
                {opt.description}
              </p>
            </button>
          );
        })}
      </div>
    </div>
  );
}
