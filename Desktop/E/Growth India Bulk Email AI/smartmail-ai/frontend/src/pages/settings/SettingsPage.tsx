import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { ConnectedEmailAccountsList } from "@/components/email-accounts/ConnectedEmailAccountsList";
import { ProviderCards } from "@/components/email-accounts/ProviderCards";
import { SmtpConnectionForm } from "@/components/email-accounts/SmtpConnectionForm";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import {
  disconnectEmailAccount,
  getGmailConnectUrl,
  getOutlookConnectUrl,
  listEmailAccounts,
  validateEmailAccount,
} from "@/services/emailAccount.service";
import type { EmailAccount, EmailProvider } from "@/types/emailAccount";

export function SettingsPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [accounts, setAccounts] = useState<EmailAccount[] | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [redirectingProvider, setRedirectingProvider] =
    useState<EmailProvider | null>(null);
  const [smtpFormOpen, setSmtpFormOpen] = useState(false);
  const [busyAccountId, setBusyAccountId] = useState<string | null>(null);

  const [bannerError, setBannerError] = useState<string | null>(null);
  const [bannerSuccess, setBannerSuccess] = useState<string | null>(null);

  const fetchAccounts = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);
    try {
      const res = await listEmailAccounts();
      setAccounts(res.data);
    } catch (err) {
      setLoadError(
        err instanceof Error
          ? err.message
          : "Unable to load workspace email accounts."
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchAccounts();
  }, [fetchAccounts]);

  useEffect(() => {
    const provider = searchParams.get("provider");
    const statusParam = searchParams.get("status");
    const emailParam = searchParams.get("email");
    const errorParam = searchParams.get("error");

    if (statusParam === "connected" && provider) {
      setBannerSuccess(
        `Connected ${provider.toUpperCase()} account${
          emailParam ? ` (${emailParam})` : ""
        } successfully.`
      );
      setBannerError(null);
      setSearchParams({}, { replace: true });
      void fetchAccounts();
    } else if (statusParam === "error") {
      setBannerError(
        errorParam || "Email provider authorization failed or was cancelled."
      );
      setBannerSuccess(null);
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, setSearchParams, fetchAccounts]);

  const handleOAuthStart = async (provider: "gmail" | "outlook") => {
    setBannerError(null);
    setBannerSuccess(null);
    setRedirectingProvider(provider);
    try {
      const res =
        provider === "gmail"
          ? await getGmailConnectUrl()
          : await getOutlookConnectUrl();
      window.location.assign(res.authorization_url);
    } catch (err) {
      setRedirectingProvider(null);
      setBannerError(
        err instanceof Error
          ? err.message
          : `Unable to start ${provider} OAuth authorization.`
      );
    }
  };

  const handleSmtpConnected = (account: EmailAccount, message: string) => {
    setBannerError(null);
    setBannerSuccess(message);
    setSmtpFormOpen(false);
    setAccounts((prev) => {
      if (!prev) return [account];
      const exists = prev.some((item) => item.id === account.id);
      return exists
        ? prev.map((item) => (item.id === account.id ? account : item))
        : [account, ...prev];
    });
  };

  const handleValidateAccount = async (accountId: string) => {
    setBannerError(null);
    setBannerSuccess(null);
    setBusyAccountId(accountId);
    try {
      const res = await validateEmailAccount(accountId);
      setAccounts((prev) =>
        prev ? prev.map((item) => (item.id === accountId ? res.data : item)) : prev
      );
      setBannerSuccess(res.message);
    } catch (err) {
      setBannerError(
        err instanceof Error ? err.message : "Account validation failed."
      );
      void fetchAccounts();
    } finally {
      setBusyAccountId(null);
    }
  };

  const handleReconnect = (account: EmailAccount) => {
    if (account.provider === "gmail") {
      void handleOAuthStart("gmail");
    } else if (account.provider === "outlook") {
      void handleOAuthStart("outlook");
    } else {
      setSmtpFormOpen(true);
    }
  };

  const handleDisconnect = async (accountId: string) => {
    setBannerError(null);
    setBannerSuccess(null);
    setBusyAccountId(accountId);
    try {
      const res = await disconnectEmailAccount(accountId);
      setAccounts((prev) =>
        prev ? prev.map((item) => (item.id === accountId ? res.data : item)) : prev
      );
      setBannerSuccess(res.message);
    } catch (err) {
      setBannerError(
        err instanceof Error ? err.message : "Unable to disconnect account."
      );
    } finally {
      setBusyAccountId(null);
    }
  };

  return (
    <div className="space-y-8">
      <div className="border-b border-white/10 pb-6">
        <Badge variant="accent" className="mb-4">
          SETTINGS // EMAIL ACCOUNTS
        </Badge>
        <h1 className="text-2xl font-light tracking-tight text-white sm:text-3xl">
          Email Accounts
        </h1>
        <p className="mt-2 text-sm font-light text-[#71717A]">
          Connect and manage your email accounts in one workspace.
        </p>
      </div>

      {bannerError && <Alert variant="error">{bannerError}</Alert>}
      {bannerSuccess && <Alert variant="success">{bannerSuccess}</Alert>}

      <ProviderCards
        redirectingProvider={redirectingProvider}
        smtpFormOpen={smtpFormOpen}
        onConnectGmail={() => void handleOAuthStart("gmail")}
        onConnectOutlook={() => void handleOAuthStart("outlook")}
        onToggleSmtp={() => setSmtpFormOpen((prev) => !prev)}
      />

      {smtpFormOpen && (
        <SmtpConnectionForm onAccountConnected={handleSmtpConnected} />
      )}

      <ConnectedEmailAccountsList
        accounts={accounts}
        isLoading={isLoading}
        error={loadError}
        busyAccountId={busyAccountId}
        onRetry={() => void fetchAccounts()}
        onValidate={(id) => void handleValidateAccount(id)}
        onReconnect={handleReconnect}
        onDisconnect={(id) => void handleDisconnect(id)}
      />
    </div>
  );
}
