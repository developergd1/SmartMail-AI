import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import type { CampaignAnalyticsData } from "@/types/campaign.types";

interface CampaignAnalyticsPanelProps {
  analytics: CampaignAnalyticsData;
}

export function CampaignAnalyticsPanel({
  analytics,
}: CampaignAnalyticsPanelProps) {
  const { campaign, error_breakdown } = analytics;
  const metrics = [
    { label: "Total Imported", value: campaign.total_recipients, cls: "text-white" },
    { label: "Sent", value: campaign.sent_count, cls: "text-emerald-400" },
    { label: "Failed", value: campaign.failed_count, cls: "text-rose-400" },
    { label: "Pending / Queued", value: campaign.pending_count, cls: "text-indigo-300" },
    { label: "Bounced", value: campaign.bounced_count, cls: "text-amber-300" },
    { label: "Skipped / Suppressed", value: campaign.skipped_count, cls: "text-zinc-400" },
  ];

  return (
    <div className="border border-white/10 bg-[#0F0F11] p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-normal text-white">
            Campaign Delivery & Progress Analytics
          </h3>
          <p className="text-xs font-light text-[#A1A1AA]">
            Tracks provider-accepted submissions and failures; SmartMail AI does not fabricate open rates or unverified inbox delivery claims.
          </p>
        </div>
        <Badge variant="accent">
          {campaign.progress_percentage.toFixed(1)}% Complete
        </Badge>
      </div>

      <div className="h-2 w-full bg-[#18181B] overflow-hidden">
        <div
          className="h-full bg-[#6366F1] transition-all"
          style={{ width: `${Math.min(100, campaign.progress_percentage)}%` }}
        />
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {metrics.map((m) => (
          <div
            key={m.label}
            className="border border-white/10 bg-[#0A0A0A] px-3.5 py-3"
          >
            <p className="font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
              {m.label}
            </p>
            <p className={`mt-1 text-xl font-light ${m.cls}`}>{m.value}</p>
          </div>
        ))}
      </div>

      {campaign.pause_reason && (
        <Alert variant="info" className="text-xs">
          Campaign Notice: {campaign.pause_reason}
        </Alert>
      )}

      {Object.keys(error_breakdown).length > 0 && (
        <div className="border-t border-white/10 pt-3">
          <p className="font-mono-light text-[11px] uppercase tracking-wider text-[#71717A]">
            Failure Breakdown
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {Object.entries(error_breakdown).map(([cat, count]) => (
              <Badge key={cat} variant="error">
                {cat.replace(/_/g, " ")}: {count}
              </Badge>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
