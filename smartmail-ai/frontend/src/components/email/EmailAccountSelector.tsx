import { Link } from "react-router-dom";
import { AlertCircle, Mail } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import type { EmailAccount } from "@/types/emailAccount";

interface EmailAccountSelectorProps {
  accounts: EmailAccount[];
  selectedAccountId: string;
  isLoading: boolean;
  loadError: string | null;
  onSelect: (accountId: string) => void;
}

export function EmailAccountSelector({
  accounts,
  selectedAccountId,
  isLoading,
  loadError,
  onSelect,
}: EmailAccountSelectorProps) {
  const usableAccounts = accounts.filter(
    (acc) => acc.account_status !== "disconnected"
  );
  const selected = usableAccounts.find((acc) => acc.id === selectedAccountId);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Label htmlFor="compose-from-account">From Account</Label>
        {selected && (
          <div className="flex items-center gap-2">
            <Badge variant="neutral">{selected.provider.toUpperCase()}</Badge>
            <Badge
              variant={
                selected.account_status === "connected" ? "ok" : "error"
              }
            >
              {selected.account_status.replace(/_/g, " ")}
            </Badge>
          </div>
        )}
      </div>

      {isLoading ? (
        <div className="h-10 w-full animate-pulse border border-white/10 bg-[#0A0A0A]" />
      ) : usableAccounts.length === 0 ? (
        <Alert variant={loadError ? "error" : "info"} className="text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="flex items-center gap-2">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              {loadError
                ? loadError
                : "No connected email account found. Connect Gmail, Outlook, or SMTP before sending."}
            </span>
            <Link
              to="/settings"
              className="font-mono-light text-[11px] uppercase tracking-wider text-[#6366F1] hover:underline"
            >
              Connect Account →
            </Link>
          </div>
        </Alert>
      ) : (
        <div className="relative">
          <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#71717A]" />
          <select
            id="compose-from-account"
            aria-label="From Account"
            value={selectedAccountId}
            onChange={(e) => onSelect(e.target.value)}
            className="h-10 w-full border border-white/10 bg-[#0A0A0A] pl-9 pr-3 text-sm font-light text-white focus:border-[#6366F1] focus:outline-none"
          >
            {usableAccounts.map((acc) => (
              <option key={acc.id} value={acc.id}>
                {acc.display_name} &lt;{acc.email_address}&gt; ({acc.provider.toUpperCase()} — {acc.account_status.replace(/_/g, " ")})
              </option>
            ))}
          </select>
        </div>
      )}

      {selected && selected.account_status === "reconnect_required" && (
        <Alert variant="error" className="text-xs">
          This account requires reauthorization.{" "}
          <Link to="/settings" className="underline">
            Reconnect in Settings
          </Link>{" "}
          before sending.
        </Alert>
      )}
    </div>
  );
}
