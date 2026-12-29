import { Mail, Server, ShieldCheck } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { EmailProvider } from "@/types/emailAccount";

interface ProviderCardsProps {
  redirectingProvider: EmailProvider | null;
  smtpFormOpen: boolean;
  onConnectGmail: () => void;
  onConnectOutlook: () => void;
  onToggleSmtp: () => void;
}

export function ProviderCards({
  redirectingProvider,
  smtpFormOpen,
  onConnectGmail,
  onConnectOutlook,
  onToggleSmtp,
}: ProviderCardsProps) {
  return (
    <section
      aria-label="Email providers"
      className="grid grid-cols-1 gap-4 md:grid-cols-3"
    >
      {/* Gmail Card */}
      <div className="flex flex-col justify-between border border-white/10 bg-[#0F0F11] p-6">
        <div>
          <div className="flex items-center justify-between">
            <span className="flex h-9 w-9 items-center justify-center border border-white/10 bg-[#18181B]">
              <Mail className="h-4 w-4 text-[#6366F1]" />
            </span>
            <span className="font-mono-light text-[10px] uppercase tracking-[0.16em] text-[#71717A]">
              OAuth 2.0 + PKCE
            </span>
          </div>
          <h2 className="mt-4 text-base font-normal text-white">Gmail</h2>
          <p className="mt-1.5 text-xs font-light leading-relaxed text-[#71717A]">
            Connect your Google Workspace or personal Gmail account securely via
            Google OAuth.
          </p>
        </div>

        <Button
          type="button"
          variant="primary"
          size="sm"
          disabled={redirectingProvider !== null}
          onClick={onConnectGmail}
          className="mt-6 w-full justify-center"
        >
          {redirectingProvider === "gmail"
            ? "Redirecting to Google..."
            : "Connect Gmail"}
        </Button>
      </div>

      {/* Outlook Card */}
      <div className="flex flex-col justify-between border border-white/10 bg-[#0F0F11] p-6">
        <div>
          <div className="flex items-center justify-between">
            <span className="flex h-9 w-9 items-center justify-center border border-white/10 bg-[#18181B]">
              <ShieldCheck className="h-4 w-4 text-[#6366F1]" />
            </span>
            <span className="font-mono-light text-[10px] uppercase tracking-[0.16em] text-[#71717A]">
              Microsoft Graph
            </span>
          </div>
          <h2 className="mt-4 text-base font-normal text-white">Outlook</h2>
          <p className="mt-1.5 text-xs font-light leading-relaxed text-[#71717A]">
            Connect your Microsoft 365 or Outlook.com account using Microsoft
            OAuth 2.0.
          </p>
        </div>

        <Button
          type="button"
          variant="primary"
          size="sm"
          disabled={redirectingProvider !== null}
          onClick={onConnectOutlook}
          className="mt-6 w-full justify-center"
        >
          {redirectingProvider === "outlook"
            ? "Redirecting to Microsoft..."
            : "Connect Outlook"}
        </Button>
      </div>

      {/* Custom SMTP Card */}
      <div className="flex flex-col justify-between border border-white/10 bg-[#0F0F11] p-6">
        <div>
          <div className="flex items-center justify-between">
            <span className="flex h-9 w-9 items-center justify-center border border-white/10 bg-[#18181B]">
              <Server className="h-4 w-4 text-[#6366F1]" />
            </span>
            <span className="font-mono-light text-[10px] uppercase tracking-[0.16em] text-[#71717A]">
              TLS / STARTTLS
            </span>
          </div>
          <h2 className="mt-4 text-base font-normal text-white">
            Custom SMTP
          </h2>
          <p className="mt-1.5 text-xs font-light leading-relaxed text-[#71717A]">
            Connect Gmail SMTP, Outlook SMTP, or your own business domain mail
            server.
          </p>
        </div>

        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onToggleSmtp}
          className="mt-6 w-full justify-center"
        >
          {smtpFormOpen ? "Hide SMTP Form" : "Connect Custom SMTP"}
        </Button>
      </div>
    </section>
  );
}
