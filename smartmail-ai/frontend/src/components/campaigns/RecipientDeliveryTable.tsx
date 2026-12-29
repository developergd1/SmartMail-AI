import { RotateCcw } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { CampaignRecipientPage } from "@/types/campaign.types";

interface RecipientDeliveryTableProps {
  recipients: CampaignRecipientPage | null;
  search: string;
  statusFilter: string;
  actionBusy?: boolean;
  onSearchChange: (value: string) => void;
  onStatusFilterChange: (value: string) => void;
  onPageChange: (page: number) => void;
  onRetryRecipient?: (recipientId: string) => void;
}

export function RecipientDeliveryTable({
  recipients,
  search,
  statusFilter,
  actionBusy = false,
  onSearchChange,
  onStatusFilterChange,
  onPageChange,
  onRetryRecipient,
}: RecipientDeliveryTableProps) {
  return (
    <div className="border border-white/10 bg-[#0F0F11] p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-sm font-normal text-white">
          Recipient Delivery Breakdown
        </h2>
        <div className="flex flex-wrap gap-2">
          <Input
            placeholder="Search recipient email or name..."
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            className="w-60"
          />
          <select
            aria-label="Filter recipient delivery status"
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value)}
            className="h-10 border border-white/10 bg-[#0A0A0A] px-3 text-xs font-light text-white"
          >
            <option value="all">All Execution Statuses</option>
            <option value="sent">Sent</option>
            <option value="failed">Failed</option>
            <option value="queued">Queued</option>
            <option value="processing">Processing</option>
            <option value="sending">Sending</option>
            <option value="pending">Pending</option>
            <option value="bounced">Bounced</option>
            <option value="suppressed">Suppressed</option>
            <option value="skipped">Skipped</option>
          </select>
        </div>
      </div>

      <div className="overflow-x-auto border border-white/10 bg-[#0A0A0A]">
        <table className="w-full text-left text-xs font-light text-[#A1A1AA]">
          <thead className="border-b border-white/10 bg-[#18181B] font-mono-light text-[11px] uppercase text-[#71717A]">
            <tr>
              <th className="px-3 py-2.5">Recipient</th>
              <th className="px-3 py-2.5">Personalized Subject</th>
              <th className="px-3 py-2.5">Status</th>
              <th className="px-3 py-2.5">Attempts</th>
              <th className="px-3 py-2.5">Provider ID</th>
              <th className="px-3 py-2.5">Failure Reason</th>
              <th className="px-3 py-2.5">Sent At</th>
              <th className="px-3 py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.06]">
            {!recipients || recipients.items.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-6 text-center text-[#71717A]">
                  No recipients match the current filter.
                </td>
              </tr>
            ) : (
              recipients.items.map((r) => {
                const canRetry =
                  Boolean(onRetryRecipient) &&
                  r.status === "failed" &&
                  r.validation_status === "valid" &&
                  r.error_category !== "invalid_recipient" &&
                  !r.provider_message_id;

                return (
                  <tr key={r.id}>
                    <td className="px-3 py-2.5">
                      <p className="text-white">
                        {r.normalized_email || r.raw_email || "—"}
                      </p>
                      <p className="text-[11px] text-[#71717A]">
                        {r.name || "—"}
                        {r.company ? ` • ${r.company}` : ""}
                      </p>
                    </td>
                    <td className="px-3 py-2.5 max-w-[180px] truncate text-white/80">
                      {r.personalized_subject || "—"}
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge
                        variant={
                          r.status === "sent"
                            ? "ok"
                            : r.status === "failed" || r.status === "bounced"
                              ? "error"
                              : "neutral"
                        }
                      >
                        {r.status.toUpperCase()}
                      </Badge>
                    </td>
                    <td className="px-3 py-2.5">{r.attempt_count}</td>
                    <td className="px-3 py-2.5 font-mono-light text-[11px]">
                      {r.provider_message_id || "—"}
                    </td>
                    <td className="px-3 py-2.5 max-w-xs truncate text-rose-300">
                      {r.error_message || r.validation_reason || "—"}
                    </td>
                    <td className="px-3 py-2.5 font-mono-light text-[11px]">
                      {r.sent_at ? new Date(r.sent_at).toLocaleString() : "—"}
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      {canRetry ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={actionBusy}
                          onClick={() => onRetryRecipient?.(r.id)}
                        >
                          <RotateCcw className="h-3 w-3" />
                          Retry
                        </Button>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {recipients && recipients.total_pages > 1 && (
        <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
          <span>
            Page {recipients.page} of {recipients.total_pages}
          </span>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={recipients.page <= 1}
              onClick={() => onPageChange(Math.max(1, recipients.page - 1))}
            >
              Previous
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={recipients.page >= recipients.total_pages}
              onClick={() => onPageChange(recipients.page + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
