import { CampaignAnalyticsPanel } from "@/components/campaigns/CampaignAnalytics";
import type { CampaignAnalyticsData } from "@/types/campaign.types";

interface CampaignProgressProps {
  analytics: CampaignAnalyticsData;
}

export function CampaignProgress({ analytics }: CampaignProgressProps) {
  const { campaign } = analytics;
  const totalProcessed =
    campaign.sent_count + campaign.failed_count + campaign.bounced_count;
  const remaining = Math.max(0, campaign.pending_count);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 border border-white/10 bg-[#0F0F11] p-4 text-xs sm:grid-cols-4">
        <div>
          <span className="block font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
            Sending Mode
          </span>
          <span className="mt-1 block text-white">
            {campaign.sending_mode === "bcc_bulk"
              ? "BCC Bulk"
              : "Individual (1-to-1)"}
          </span>
        </div>
        <div>
          <span className="block font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
            Sending Account
          </span>
          <span className="mt-1 block truncate text-white">
            {campaign.sender_email || "Not selected"}
          </span>
        </div>
        <div>
          <span className="block font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
            Processed / Remaining
          </span>
          <span className="mt-1 block text-white">
            {totalProcessed} processed • {remaining} remaining
          </span>
        </div>
        <div>
          <span className="block font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
            Started At
          </span>
          <span className="mt-1 block text-white">
            {campaign.started_at
              ? new Date(campaign.started_at).toLocaleString()
              : campaign.scheduled_at
                ? `Scheduled: ${new Date(campaign.scheduled_at).toLocaleString()}`
                : "Not started"}
          </span>
        </div>
      </div>

      <CampaignAnalyticsPanel analytics={analytics} />
    </div>
  );
}
