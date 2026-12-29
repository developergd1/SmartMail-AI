import { RefreshCw, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { EmailAccount } from "@/types/emailAccount";
import type { EmailHistoryQueryParams } from "@/types/emailHistory.types";

interface EmailHistoryFiltersProps {
  query: EmailHistoryQueryParams;
  accounts: EmailAccount[];
  isLoading: boolean;
  onUpdate: (patch: Partial<EmailHistoryQueryParams>) => void;
  onRefresh: () => void;
}

export function EmailHistoryFilters({
  query,
  accounts,
  isLoading,
  onUpdate,
  onRefresh,
}: EmailHistoryFiltersProps) {
  return (
    <div className="border border-white/10 bg-[#0F0F11] p-3 space-y-3 sm:p-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
        <div className="relative sm:col-span-2 lg:col-span-4">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#71717A]" />
          <input
            type="text"
            aria-label="Search email history"
            value={query.search}
            onChange={(e) => onUpdate({ search: e.target.value })}
            placeholder="Search subject, recipient, sender..."
            className="h-9 w-full border border-white/10 bg-[#0A0A0A] pl-9 pr-3 text-xs font-light text-white placeholder:text-[#71717A] focus:border-[#6366F1] focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by status"
          value={query.status}
          onChange={(e) =>
            onUpdate({
              status: e.target.value as EmailHistoryQueryParams["status"],
            })
          }
          className="h-9 w-full border border-white/10 bg-[#0A0A0A] px-2.5 text-xs font-light text-white focus:border-[#6366F1] focus:outline-none lg:col-span-2"
        >
          <option value="all">All Statuses</option>
          <option value="sent">Sent</option>
          <option value="draft">Drafts</option>
          <option value="failed">Failed</option>
          <option value="sending">Sending</option>
        </select>

        <select
          aria-label="Filter by provider"
          value={query.provider}
          onChange={(e) =>
            onUpdate({
              provider: e.target.value as EmailHistoryQueryParams["provider"],
            })
          }
          className="h-9 w-full border border-white/10 bg-[#0A0A0A] px-2.5 text-xs font-light text-white focus:border-[#6366F1] focus:outline-none lg:col-span-2"
        >
          <option value="all">All Providers</option>
          <option value="gmail">Gmail</option>
          <option value="outlook">Outlook</option>
          <option value="smtp">Custom SMTP</option>
        </select>

        <select
          aria-label="Filter by account"
          value={query.emailAccountId}
          onChange={(e) => onUpdate({ emailAccountId: e.target.value })}
          className="h-9 w-full border border-white/10 bg-[#0A0A0A] px-2.5 text-xs font-light text-white focus:border-[#6366F1] focus:outline-none lg:col-span-2"
        >
          <option value="">All Accounts</option>
          {accounts.map((acc) => (
            <option key={acc.id} value={acc.id}>
              {acc.email_address}
            </option>
          ))}
        </select>

        <div className="flex items-center gap-2 lg:col-span-2">
          <select
            aria-label="Sort emails"
            value={`${query.sortBy}:${query.sortOrder}`}
            onChange={(e) => {
              const [sortBy, sortOrder] = e.target.value.split(":") as [
                EmailHistoryQueryParams["sortBy"],
                EmailHistoryQueryParams["sortOrder"],
              ];
              onUpdate({ sortBy, sortOrder });
            }}
            className="h-9 flex-1 border border-white/10 bg-[#0A0A0A] px-2 text-xs font-light text-white focus:border-[#6366F1] focus:outline-none"
          >
            <option value="created_at:desc">Newest First</option>
            <option value="created_at:asc">Oldest First</option>
            <option value="sent_at:desc">Recently Sent</option>
            <option value="subject:asc">Subject A-Z</option>
            <option value="subject:desc">Subject Z-A</option>
          </select>

          <Button
            type="button"
            variant="outline"
            size="sm"
            aria-label="Refresh email history"
            disabled={isLoading}
            onClick={onRefresh}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
          </Button>
        </div>
      </div>
    </div>
  );
}
