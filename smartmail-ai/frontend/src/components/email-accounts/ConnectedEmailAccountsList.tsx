import { useState } from "react";
import { AlertTriangle, Mail, RefreshCw, Trash2 } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { EmailAccount, EmailAccountStatus } from "@/types/emailAccount";

interface ConnectedEmailAccountsListProps {
  accounts: EmailAccount[] | null;
  isLoading: boolean;
  error: string | null;
  busyAccountId: string | null;
  onRetry: () => void;
  onValidate: (accountId: string) => void;
  onReconnect: (account: EmailAccount) => void;
  onDisconnect: (accountId: string) => void;
  onSetDefault?: (accountId: string) => void;
}

function statusBadgeVariant(status: EmailAccountStatus) {
  switch (status) {
    case "connected":
      return "ok" as const;
    case "disconnected":
      return "neutral" as const;
    default:
      return "error" as const;
  }
}

export function ConnectedEmailAccountsList({
  accounts,
  isLoading,
  error,
  busyAccountId,
  onRetry,
  onValidate,
  onReconnect,
  onDisconnect,
  onSetDefault,
}: ConnectedEmailAccountsListProps) {
  const [confirmDisconnectId, setConfirmDisconnectId] = useState<string | null>(
    null
  );

  return (
    <section
      aria-label="Connected accounts list"
      className="border border-white/10 bg-[#0F0F11] p-4 sm:p-6"
    >
      <div className="border-b border-white/[0.06] pb-4">
        <h2 className="text-lg font-medium text-white">
          Workspace Email Accounts
        </h2>
        <p className="mt-1 text-sm font-normal text-[#A1A1AA]">
          All connected, expired, and disconnected email accounts in your
          workspace.
        </p>
      </div>

      {isLoading && (
        <div className="mt-5 space-y-3" data-testid="email-accounts-skeleton">
          <div className="h-20 w-full animate-pulse bg-white/[0.06]" />
          <div className="h-20 w-full animate-pulse bg-white/[0.06]" />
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
        <div className="mt-5 border border-white/[0.06] bg-[#0A0A0A] p-8 text-center">
          <div className="mx-auto flex h-10 w-10 items-center justify-center border border-white/10 bg-[#18181B]">
            <Mail className="h-4 w-4 text-[#6366F1]" />
          </div>
          <p className="mt-4 text-sm font-normal text-white">
            No email accounts connected yet.
          </p>
          <p className="mx-auto mt-1.5 max-w-md text-xs font-light text-[#71717A]">
            Choose Gmail, Outlook, or Custom SMTP above to link an email account
            to your workspace.
          </p>
        </div>
      )}

      {!isLoading && !error && accounts && accounts.length > 0 && (
        <ul className="mt-5 divide-y divide-white/[0.06] border border-white/[0.06] bg-[#0A0A0A]">
          {accounts.map((account) => {
            const isBusy = busyAccountId === account.id;
            const needsReconnect =
              account.account_status === "reconnect_required" ||
              account.account_status === "expired" ||
              account.account_status === "connection_failed" ||
              account.account_status === "disconnected";
            const isConfirming = confirmDisconnectId === account.id;

            return (
              <li key={account.id} className="p-4 sm:p-5">
                <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-base font-medium text-white">
                        {account.display_name}
                      </span>
                      <Badge variant="neutral">{account.provider}</Badge>
                      <Badge variant={statusBadgeVariant(account.account_status)}>
                        {account.account_status.replace(/_/g, " ")}
                      </Badge>
                      {account.is_default && (
                        <Badge variant="accent">Default</Badge>
                      )}
                    </div>

                    <p className="truncate font-mono-light text-sm text-[#D4D4D8]">
                      {account.email_address}
                    </p>

                    <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs font-normal text-[#A1A1AA]">
                      <span>
                        Connected:{" "}
                        {account.connected_at
                          ? new Date(account.connected_at).toLocaleDateString()
                          : "—"}
                      </span>
                      {account.last_validated_at && (
                        <span>
                          Last Validated:{" "}
                          {new Date(account.last_validated_at).toLocaleString()}
                        </span>
                      )}
                      {account.smtp_host && (
                        <span>
                          Server: {account.smtp_host}:{account.smtp_port}
                        </span>
                      )}
                    </div>

                    {needsReconnect && account.account_status !== "disconnected" && (
                      <div className="mt-2 inline-flex items-center gap-2 text-xs font-light text-amber-300">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        <span>
                          Reconnection required before this account can be used.
                        </span>
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {onSetDefault &&
                      account.account_status !== "disconnected" &&
                      !account.is_default && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={isBusy}
                          onClick={() => onSetDefault(account.id)}
                        >
                          Set Default
                        </Button>
                      )}

                    {account.account_status !== "disconnected" && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={isBusy}
                        onClick={() => onValidate(account.id)}
                      >
                        <RefreshCw
                          className={`h-3.5 w-3.5 ${isBusy ? "animate-spin" : ""}`}
                        />
                        Validate
                      </Button>
                    )}

                    {needsReconnect && (
                      <Button
                        type="button"
                        variant="primary"
                        size="sm"
                        disabled={isBusy}
                        onClick={() => onReconnect(account)}
                      >
                        Reconnect
                      </Button>
                    )}

                    {account.account_status !== "disconnected" && !isConfirming && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={isBusy}
                        onClick={() => setConfirmDisconnectId(account.id)}
                        className="text-rose-300 hover:bg-rose-500/10 hover:text-rose-200"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Disconnect
                      </Button>
                    )}
                  </div>
                </div>

                {isConfirming && (
                  <div className="mt-4 flex flex-col justify-between gap-3 border border-rose-500/30 bg-rose-500/10 px-4 py-3 sm:flex-row sm:items-center">
                    <p className="text-xs font-light text-rose-200">
                      Disconnect {account.email_address}? Stored OAuth tokens or
                      SMTP passwords will be permanently wiped.
                    </p>
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => setConfirmDisconnectId(null)}
                      >
                        Cancel
                      </Button>
                      <Button
                        type="button"
                        variant="primary"
                        size="sm"
                        disabled={isBusy}
                        onClick={() => {
                          setConfirmDisconnectId(null);
                          onDisconnect(account.id);
                        }}
                        className="border-rose-500 bg-rose-600 hover:bg-rose-500"
                      >
                        Confirm Disconnect
                      </Button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
