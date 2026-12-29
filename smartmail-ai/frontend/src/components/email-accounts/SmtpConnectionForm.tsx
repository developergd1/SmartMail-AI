import { useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import {
  connectSmtpAccount,
  testSmtpConnection,
} from "@/services/emailAccount.service";
import type { EmailAccount, SmtpEncryptionType } from "@/types/emailAccount";
import { validateEmailFormat } from "@/utils/validation";

interface SmtpConnectionFormProps {
  onAccountConnected: (account: EmailAccount, message: string) => void;
}

export function SmtpConnectionForm({
  onAccountConnected,
}: SmtpConnectionFormProps) {
  const [displayName, setDisplayName] = useState("");
  const [emailAddress, setEmailAddress] = useState("");
  const [smtpHost, setSmtpHost] = useState("");
  const [smtpPort, setSmtpPort] = useState("587");
  const [smtpUsername, setSmtpUsername] = useState("");
  const [smtpPassword, setSmtpPassword] = useState("");
  const [encryption, setEncryption] = useState<SmtpEncryptionType>("starttls");

  const [isTesting, setIsTesting] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [testSuccess, setTestSuccess] = useState<string | null>(null);

  const handleEncryptionChange = (next: SmtpEncryptionType) => {
    setEncryption(next);
    if (next === "ssl_tls" && smtpPort === "587") {
      setSmtpPort("465");
    } else if (next === "starttls" && smtpPort === "465") {
      setSmtpPort("587");
    }
  };

  const validateFields = (requireDisplayName: boolean): number | null => {
    if (requireDisplayName && !displayName.trim()) {
      setError("Account display name is required.");
      return null;
    }
    const emailErr = validateEmailFormat(emailAddress);
    if (emailErr) {
      setError(emailErr);
      return null;
    }
    if (!smtpHost.trim() || smtpHost.includes("://") || smtpHost.includes(" ")) {
      setError("Enter a valid SMTP hostname (for example, smtp.example.com).");
      return null;
    }
    const parsedPort = Number(smtpPort);
    if (!Number.isInteger(parsedPort) || parsedPort < 1 || parsedPort > 65535) {
      setError("SMTP port must be a valid number between 1 and 65535.");
      return null;
    }
    if (!smtpUsername.trim()) {
      setError("SMTP username is required.");
      return null;
    }
    if (!smtpPassword) {
      setError("SMTP password or app password is required.");
      return null;
    }
    return parsedPort;
  };

  const handleTestConnection = async () => {
    setError(null);
    setTestSuccess(null);

    const parsedPort = validateFields(false);
    if (parsedPort === null) return;

    setIsTesting(true);
    try {
      const res = await testSmtpConnection({
        display_name: displayName.trim() || undefined,
        email_address: emailAddress.trim(),
        smtp_host: smtpHost.trim(),
        smtp_port: parsedPort,
        smtp_username: smtpUsername.trim(),
        smtp_password: smtpPassword,
        smtp_encryption: encryption,
      });
      setTestSuccess(res.message);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "SMTP connection test failed."
      );
    } finally {
      setIsTesting(false);
    }
  };

  const handleConnectSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setTestSuccess(null);

    const parsedPort = validateFields(true);
    if (parsedPort === null) return;

    setIsConnecting(true);
    try {
      const res = await connectSmtpAccount({
        display_name: displayName.trim(),
        email_address: emailAddress.trim(),
        smtp_host: smtpHost.trim(),
        smtp_port: parsedPort,
        smtp_username: smtpUsername.trim(),
        smtp_password: smtpPassword,
        smtp_encryption: encryption,
      });
      setDisplayName("");
      setEmailAddress("");
      setSmtpHost("");
      setSmtpPort("587");
      setSmtpUsername("");
      setSmtpPassword("");
      setEncryption("starttls");
      onAccountConnected(res.data, res.message);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to connect SMTP account."
      );
    } finally {
      setIsConnecting(false);
    }
  };

  return (
    <section
      aria-label="Custom SMTP configuration"
      className="border border-white/10 bg-[#0F0F11] p-4 sm:p-6"
    >
      <div className="border-b border-white/[0.06] pb-4">
        <h2 className="text-base font-normal text-white">
          Configure Custom SMTP Account
        </h2>
        <p className="mt-1 text-xs font-light text-[#71717A]">
          Test connectivity and save encrypted SMTP credentials without sending
          an email.
        </p>
      </div>

      {error && (
        <Alert variant="error" className="mt-5">
          {error}
        </Alert>
      )}
      {testSuccess && (
        <Alert variant="success" className="mt-5">
          {testSuccess}
        </Alert>
      )}

      <form onSubmit={handleConnectSubmit} className="mt-6 space-y-5" noValidate>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="smtp-display-name">Display Name</Label>
            <Input
              id="smtp-display-name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Work Mail"
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="smtp-email">Email Address</Label>
            <Input
              id="smtp-email"
              type="email"
              value={emailAddress}
              onChange={(e) => setEmailAddress(e.target.value)}
              placeholder="sender@yourdomain.com"
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="smtp-host">SMTP Host</Label>
            <Input
              id="smtp-host"
              value={smtpHost}
              onChange={(e) => setSmtpHost(e.target.value)}
              placeholder="smtp.yourdomain.com"
              required
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="smtp-port">Port</Label>
              <Input
                id="smtp-port"
                type="number"
                min={1}
                max={65535}
                value={smtpPort}
                onChange={(e) => setSmtpPort(e.target.value)}
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="smtp-encryption">Encryption Type</Label>
              <select
                id="smtp-encryption"
                value={encryption}
                onChange={(e) =>
                  handleEncryptionChange(e.target.value as SmtpEncryptionType)
                }
                className="flex h-11 w-full border border-white/15 bg-[#0A0A0A] px-3 text-sm font-light text-white focus:border-[#6366F1] focus:outline-none"
              >
                <option value="starttls">STARTTLS</option>
                <option value="ssl_tls">SSL/TLS</option>
              </select>
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="smtp-username">Username</Label>
            <Input
              id="smtp-username"
              value={smtpUsername}
              onChange={(e) => setSmtpUsername(e.target.value)}
              placeholder="sender@yourdomain.com"
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="smtp-password">Password / App Password</Label>
            <PasswordInput
              id="smtp-password"
              autoComplete="new-password"
              value={smtpPassword}
              onChange={(e) => setSmtpPassword(e.target.value)}
              placeholder="Enter SMTP password"
              required
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 border-t border-white/[0.06] pt-5">
          <Button
            type="button"
            variant="outline"
            disabled={isTesting || isConnecting}
            onClick={() => void handleTestConnection()}
          >
            {isTesting ? "Testing Connection..." : "Test Connection"}
          </Button>
          <Button
            type="submit"
            variant="primary"
            disabled={isTesting || isConnecting}
          >
            {isConnecting ? "Connecting Account..." : "Connect Account"}
          </Button>
        </div>
      </form>
    </section>
  );
}
