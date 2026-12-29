import { Copy, ExternalLink, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { CampaignItem, CampaignStatus } from "@/types/campaign.types";

interface CampaignTableProps {
  campaigns: CampaignItem[];
  onDuplicate: (campaignId: string) => void;
  onDeleteDraft: (campaignId: string) => void;
}

export function campaignStatusBadge(status: CampaignStatus) {
  switch (status) {
    case "completed":
      return "ok" as const;
    case "failed":
    case "cancelled":
    case "completed_with_errors":
      return "error" as const;
    case "queued":
    case "sending":
    case "scheduled":
    case "validated":
      return "accent" as const;
    default:
      return "neutral" as const;
  }
}

export function CampaignTable({
  campaigns,
  onDuplicate,
  onDeleteDraft,
}: CampaignTableProps) {
  if (campaigns.length === 0) {
    return (
      <div className="border border-white/10 bg-[#0F0F11] p-10 text-center">
        <p className="text-sm font-light text-white">No bulk campaigns found.</p>
        <p className="mt-1 text-xs font-light text-[#71717A]">
          Create your first bulk campaign to import recipients from Excel or CSV, personalize templates, and send safely.
        </p>
      </div>
    );
  }

  return (
    <div className="overflow-x-auto border border-white/10 bg-[#0F0F11]">
      <table className="w-full text-left text-xs font-light text-[#A1A1AA]">
        <thead className="border-b border-white/10 bg-[#18181B] font-mono-light text-[11px] uppercase text-[#71717A]">
          <tr>
            <th className="px-4 py-3">Campaign</th>
            <th className="px-4 py-3">Recipients</th>
            <th className="px-4 py-3">Sent</th>
            <th className="px-4 py-3">Failed</th>
            <th className="px-4 py-3">Status</th>
            <th className="px-4 py-3">Created</th>
            <th className="px-4 py-3 text-right">Actions</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-white/[0.06]">
          {campaigns.map((camp) => {
            const isDraft = camp.status === "draft" || camp.status === "validated";
            return (
              <tr key={camp.id} className="hover:bg-white/[0.02]">
                <td className="px-4 py-3">
                  <Link
                    to={`/campaigns/${camp.id}`}
                    className="font-normal text-white hover:text-[#6366F1]"
                  >
                    {camp.campaign_name}
                  </Link>
                  <p className="mt-0.5 truncate max-w-xs text-[11px] text-[#71717A]">
                    {camp.sender_email || "No sender selected"} •{" "}
                    {camp.sending_mode === "bcc_bulk" ? "BCC Bulk" : "Individual (1-to-1)"}
                  </p>
                </td>
                <td className="px-4 py-3 text-white">
                  {camp.selected_recipients} / {camp.total_recipients}
                </td>
                <td className="px-4 py-3 text-emerald-400">{camp.sent_count}</td>
                <td className="px-4 py-3 text-rose-400">{camp.failed_count}</td>
                <td className="px-4 py-3">
                  <Badge variant={campaignStatusBadge(camp.status)}>
                    {camp.status.replace(/_/g, " ").toUpperCase()}
                  </Badge>
                </td>
                <td className="px-4 py-3 font-mono-light text-[11px]">
                  {new Date(camp.created_at).toLocaleDateString()}
                </td>
                <td className="px-4 py-3 text-right">
                  <div className="inline-flex items-center gap-1.5">
                    <Button asChild variant="outline" size="sm">
                      <Link to={`/campaigns/${camp.id}`}>
                        <ExternalLink className="h-3.5 w-3.5" />
                        Details
                      </Link>
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      title="Duplicate as draft"
                      onClick={() => onDuplicate(camp.id)}
                    >
                      <Copy className="h-3.5 w-3.5" />
                    </Button>
                    {isDraft && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        title="Delete draft"
                        onClick={() => onDeleteDraft(camp.id)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                      </Button>
                    )}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
