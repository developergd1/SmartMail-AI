import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { ConnectedEmailAccountsList } from "@/components/email-accounts/ConnectedEmailAccountsList";
import { ProviderCards } from "@/components/email-accounts/ProviderCards";
import { SmtpConnectionForm } from "@/components/email-accounts/SmtpConnectionForm";
import { AccountDeletionDialog } from "@/components/settings/AccountDeletionDialog";
import { AccountPreferencesForm } from "@/components/settings/AccountPreferencesForm";
import { PasswordChangeForm } from "@/components/settings/PasswordChangeForm";
import { ProfileForm } from "@/components/settings/ProfileForm";
import { WorkspaceProfileForm } from "@/components/settings/WorkspaceProfileForm";
import { Alert } from "@/components/ui/alert";
import {
  disconnectEmailAccount,
  getGmailConnectUrl,
  getOutlookConnectUrl,
  listEmailAccounts,
  setDefaultEmailAccount,
  validateEmailAccount,
} from "@/services/emailAccount.service";
import type { EmailAccount, EmailProvider } from "@/types/emailAccount";

type SettingsTab =
  | "accounts"
  | "profile"
  | "workspace"
  | "security"
  | "preferences";

const SETTINGS_TABS: Array<{ id: SettingsTab; label: string }> = [
  { id: "accounts", label: "Connected Accounts" },
  { id: "profile", label: "Profile Settings" },
  { id: "workspace", label: "Workspace Profile" },
  { id: "security", label: "Account Security" },
  { id: "preferences", label: "Preferences" },
];

export function SettingsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab = searchParams.get("tab") as SettingsTab | null;
  const [activeTab, setActiveTab] = useState<SettingsTab>(
    initialTab && SETTINGS_TABS.some((t) => t.id === initialTab)
      ? initialTab
      : "accounts"
  );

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
      setActiveTab("accounts");
      setBannerSuccess(
        `Connected ${provider.toUpperCase()} account${
          emailParam ? ` (${emailParam})` : ""
        } successfully.`
      );
      setBannerError(null);
      setSearchParams({}, { replace: true });
      void fetchAccounts();
    } else if (statusParam === "error") {
      setActiveTab("accounts");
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

  const handleSetDefault = async (accountId: string) => {
    setBannerError(null);
    setBannerSuccess(null);
    setBusyAccountId(accountId);
    try {
      const res = await setDefaultEmailAccount(accountId);
      setAccounts((prev) =>
        prev
          ? prev.map((item) => ({
              ...item,
              is_default: item.id === res.data.id,
            }))
          : prev
      );
      setBannerSuccess(res.message);
    } catch (err) {
      setBannerError(
        err instanceof Error ? err.message : "Unable to update default account."
      );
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
    <div className="space-y-6">
      <div className="border border-white/10 bg-[#0F0F11] p-4 sm:p-6">
        <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">
          {activeTab === "accounts" ? "Email Accounts" : "Settings"}
        </h1>
        <p className="mt-1.5 text-sm font-normal text-[#A1A1AA]">
          Manage connected accounts, profile details, workspace, and security.
        </p>

        <nav
          aria-label="Settings sections"
          className="mt-5 flex gap-2 overflow-x-auto pb-1 sm:flex-wrap sm:overflow-visible sm:pb-0"
        >
          {SETTINGS_TABS.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`shrink-0 whitespace-nowrap border px-3.5 py-2 text-xs font-medium transition-colors sm:px-4 sm:text-sm ${
                  active
                    ? "border-[#6366F1] bg-[#6366F1] text-white"
                    : "border-white/15 bg-[#0A0A0A] text-[#D4D4D8] hover:border-white/30 hover:text-white"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </nav>
      </div>

      {activeTab === "accounts" && (
        <div className="space-y-8">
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
            onSetDefault={(id) => void handleSetDefault(id)}
          />
        </div>
      )}

      {activeTab === "profile" && <ProfileForm />}

      {activeTab === "workspace" && <WorkspaceProfileForm />}

      {activeTab === "security" && (
        <div className="space-y-8">
          <PasswordChangeForm />
          <AccountDeletionDialog />
        </div>
      )}

      {activeTab === "preferences" && <AccountPreferencesForm />}
    </div>
  );
}
