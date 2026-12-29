import { PersonalizationPreview } from "@/components/campaigns/PersonalizationPreview";
import { Badge } from "@/components/ui/badge";
import type {
  CampaignItem,
  CampaignSendingMode,
  CampaignValidationSummary,
} from "@/types/campaign.types";

interface IndividualSendingPreviewProps {
  campaign: CampaignItem;
  sendingMode: CampaignSendingMode;
  senderLabel: string;
  validation: CampaignValidationSummary | null;
  refreshTrigger: number;
}

export function IndividualSendingPreview({
  campaign,
  sendingMode,
  senderLabel,
  validation,
  refreshTrigger,
}: IndividualSendingPreviewProps) {
  const total = validation?.total_rows ?? campaign.total_recipients;
  const valid = validation?.valid_emails ?? campaign.valid_recipients;
  const invalid = validation?.invalid_emails ?? campaign.invalid_recipients;
  const duplicate = validation?.duplicate_emails ?? campaign.duplicate_recipients;
  const selected = validation?.selected_count ?? campaign.selected_recipients;
  const excluded = Math.max(0, total - selected);

  return (
    <div className="space-y-4">
      <div className="border border-white/10 bg-[#0F0F11] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
          <div>
            <h3 className="text-sm font-normal text-white">
              Individual Campaign Review Summary
            </h3>
            <p className="text-xs font-light text-[#A1A1AA]">
              Inspect recipient counts, sender account, and per-recipient personalized output before confirming.
            </p>
          </div>
          <Badge variant={sendingMode === "individual" ? "accent" : "neutral"}>
            Mode: {sendingMode === "individual" ? "Individual (1-to-1)" : "BCC Bulk"}
          </Badge>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 text-xs">
          <div className="border border-white/10 bg-[#0A0A0A] p-3">
            <span className="block font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
              Campaign Name
            </span>
            <span className="mt-1 block truncate text-white">
              {campaign.campaign_name}
            </span>
          </div>
          <div className="border border-white/10 bg-[#0A0A0A] p-3">
            <span className="block font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
              Sender Account
            </span>
            <span className="mt-1 block truncate text-white">
              {senderLabel || campaign.sender_email || "Not selected"}
            </span>
          </div>
          <div className="border border-white/10 bg-[#0A0A0A] p-3">
            <span className="block font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
              Sending Mode
            </span>
            <span className="mt-1 block text-white">
              {sendingMode === "individual"
                ? `Individual (${selected} separate emails)`
                : `BCC Bulk (batches of ${campaign.batch_size})`}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 text-xs">
          <div className="border border-white/10 bg-[#0A0A0A] px-3 py-2.5">
            <span className="block font-mono-light text-[10px] uppercase text-[#71717A]">
              Total
            </span>
            <span className="mt-0.5 block text-base font-light text-white">
              {total}
            </span>
          </div>
          <div className="border border-white/10 bg-[#0A0A0A] px-3 py-2.5">
            <span className="block font-mono-light text-[10px] uppercase text-[#71717A]">
              Valid
            </span>
            <span className="mt-0.5 block text-base font-light text-emerald-400">
              {valid}
            </span>
          </div>
          <div className="border border-white/10 bg-[#0A0A0A] px-3 py-2.5">
            <span className="block font-mono-light text-[10px] uppercase text-[#71717A]">
              Invalid
            </span>
            <span className="mt-0.5 block text-base font-light text-rose-400">
              {invalid}
            </span>
          </div>
          <div className="border border-white/10 bg-[#0A0A0A] px-3 py-2.5">
            <span className="block font-mono-light text-[10px] uppercase text-[#71717A]">
              Duplicate
            </span>
            <span className="mt-0.5 block text-base font-light text-amber-300">
              {duplicate}
            </span>
          </div>
          <div className="border border-white/10 bg-[#0A0A0A] px-3 py-2.5">
            <span className="block font-mono-light text-[10px] uppercase text-[#71717A]">
              Excluded
            </span>
            <span className="mt-0.5 block text-base font-light text-[#A1A1AA]">
              {excluded}
            </span>
          </div>
        </div>
      </div>

      <PersonalizationPreview
        campaignId={campaign.id}
        refreshTrigger={refreshTrigger}
      />
    </div>
  );
}
