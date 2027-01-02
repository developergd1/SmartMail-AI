import { Link } from "react-router-dom";
import { Mail, Plus, RefreshCw } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { ConnectedAccountItem } from "@/types/dashboard";

interface ConnectedAccountsSectionProps {
  accounts: ConnectedAccountItem[] | null;
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
}

export function ConnectedAccountsSection({
  accounts,
  isLoading,
  error,
  onRetry,
}: ConnectedAccountsSectionProps) {
  return (
    <section
      aria-label="Connected email accounts"
      className="border border-white/10 bg-[#0F0F11] p-6"
    >
      <div className="flex flex-col justify-between gap-4 border-b border-white/[0.06] pb-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-medium text-white">
            Connected Email Accounts
          </h2>
          <p className="mt-1 text-sm font-normal text-[#A1A1AA]">
            Sender accounts linked to your workspace.
          </p>
        </div>
        <Button asChild variant="outline" size="sm">
          <Link to="/settings">
            <Plus className="h-3.5 w-3.5" />
            Connect Email Account
          </Link>
        </Button>
      </div>

      {isLoading && (
        <div className="mt-5 space-y-3" data-testid="accounts-skeleton">
          <div className="h-14 w-full animate-pulse bg-white/[0.06]" />
          <div className="h-14 w-full animate-pulse bg-white/[0.06]" />
        </div>
      )}

      {!isLoading && error && (
        <Alert
          variant="error"
          className="mt-5 flex flex-col justify-between gap-3 sm:flex-row sm:items-center"
        >
          <span>{error}</span>
          <Button type="button" variant="outline" size="sm" onClick={onRetry}>
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </Button>
        </Alert>
      )}

      {!isLoading && !error && accounts && accounts.length === 0 && (
        <div className="mt-5 border border-white/[0.06] bg-[#0A0A0A] p-6 text-center">
          <div className="mx-auto flex h-10 w-10 items-center justify-center border border-white/10 bg-[#18181B]">
            <Mail className="h-4 w-4 text-[#0898A8]" />
          </div>
          <p className="mt-4 text-sm font-normal text-white">
            No email accounts connected yet.
          </p>
          <p className="mx-auto mt-1.5 max-w-md text-xs font-light text-[#71717A]">
            Connect your email account to start managing your communication from
            SmartMail AI.
          </p>
          <Button asChild variant="primary" size="sm" className="mt-5">
            <Link to="/settings">Connect Email Account</Link>
          </Button>
        </div>
      )}

      {!isLoading && !error && accounts && accounts.length > 0 && (
        <ul className="mt-4 max-h-[340px] divide-y divide-white/[0.06] overflow-y-auto border border-white/[0.06] bg-[#0A0A0A]">
          {accounts.map((account) => (
            <li
              key={account.id}
              className="flex flex-col justify-between gap-3 px-4 py-3.5 sm:flex-row sm:items-center"
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-white">
                  {account.display_name || account.email_address}
                </p>
                <p className="truncate font-mono-light text-xs text-[#D4D4D8]">
                  {account.email_address}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <Badge variant="neutral">{account.provider}</Badge>
                <Badge
                  variant={
                    account.connection_status === "connected" ? "ok" : "error"
                  }
                >
                  {account.connection_status}
                </Badge>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
