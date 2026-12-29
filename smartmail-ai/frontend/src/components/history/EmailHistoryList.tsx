import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, Eye, Paperclip } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { EmailSendStatus } from "@/types/email.types";
import type {
  EmailHistoryListItem,
  EmailHistoryPagination,
} from "@/types/emailHistory.types";

interface EmailHistoryListProps {
  data: EmailHistoryPagination | null;
  isLoading: boolean;
  onPageChange: (page: number) => void;
  onSelectEmail: (item: EmailHistoryListItem) => void;
}

function statusBadgeVariant(status: EmailSendStatus) {
  if (status === "sent") return "ok" as const;
  if (status === "failed") return "error" as const;
  if (status === "draft") return "accent" as const;
  return "neutral" as const;
}

export function EmailHistoryList({
  data,
  isLoading,
  onPageChange,
  onSelectEmail,
}: EmailHistoryListProps) {
  if (isLoading && !data) {
    return (
      <div className="space-y-3">
        {[1, 2, 3].map((row) => (
          <div
            key={row}
            className="h-20 animate-pulse border border-white/10 bg-[#0F0F11]"
          />
        ))}
      </div>
    );
  }

  if (!data || data.items.length === 0) {
    return (
      <div className="border border-white/10 bg-[#0F0F11] p-10 text-center space-y-3">
        <p className="text-sm font-light text-white">
          No emails match your current filter.
        </p>
        <p className="text-xs font-light text-[#71717A]">
          Compose and send an email or save a draft to see it tracked here.
        </p>
        <div className="pt-2">
          <Link
            to="/compose"
            className="inline-flex items-center border border-[#6366F1]/60 bg-[#6366F1]/15 px-4 py-2 text-xs text-white hover:bg-[#6366F1]/25"
          >
            Compose Email
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="divide-y divide-white/[0.06] border border-white/10 bg-[#0F0F11]">
        {data.items.map((item) => {
          const recipientsLabel =
            item.to.length > 0
              ? item.to.join(", ")
              : item.cc.length > 0
                ? `CC: ${item.cc.join(", ")}`
                : item.bcc_count > 0
                  ? `${item.bcc_count} BCC recipient(s)`
                  : "No recipients";

          return (
            <div
              key={item.email_id}
              className="flex flex-col justify-between gap-4 p-4 transition-colors hover:bg-white/[0.02] sm:flex-row sm:items-center"
            >
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={statusBadgeVariant(item.status)}>
                    {item.status.toUpperCase()}
                  </Badge>
                  {item.provider && (
                    <Badge variant="neutral">
                      {item.provider.toUpperCase()}
                    </Badge>
                  )}
                  {item.source === "campaign" && (
                    <Badge variant="accent">
                      BULK CAMPAIGN{item.campaign_name ? `: ${item.campaign_name}` : ""}
                    </Badge>
                  )}
                  {item.attachment_count > 0 && (
                    <span className="inline-flex items-center gap-1 font-mono-light text-[11px] text-[#A1A1AA]">
                      <Paperclip className="h-3 w-3" />
                      {item.attachment_count}
                    </span>
                  )}
                  <span className="font-mono-light text-[11px] text-[#71717A]">
                    {new Date(item.sent_at || item.updated_at).toLocaleString()}
                  </span>
                </div>

                <h3 className="truncate text-sm font-normal text-white">
                  {item.subject || "(No Subject)"}
                </h3>
                <p className="truncate text-xs font-light text-[#A1A1AA]">
                  To: {recipientsLabel}
                  {item.sender_email ? ` • From: ${item.sender_email}` : ""}
                </p>
                {item.body_preview && (
                  <p className="truncate text-xs font-light text-[#71717A]">
                    {item.body_preview}
                  </p>
                )}
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => onSelectEmail(item)}
                >
                  <Eye className="h-3.5 w-3.5" />
                  View Details
                </Button>
              </div>
            </div>
          );
        })}
      </div>

      <div className="flex flex-col items-center justify-between gap-3 border border-white/10 bg-[#0F0F11] px-4 py-3 text-xs text-[#A1A1AA] sm:flex-row">
        <span>
          Page {data.page} of {data.total_pages} ({data.total} total)
        </span>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={data.page <= 1}
            onClick={() => onPageChange(data.page - 1)}
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Previous
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={data.page >= data.total_pages}
            onClick={() => onPageChange(data.page + 1)}
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );
}
