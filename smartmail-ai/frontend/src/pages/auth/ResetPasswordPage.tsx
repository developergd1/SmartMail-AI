import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { GrowthIndiaLogo } from "@/components/common/BrandMark";
import { PasswordRequirements } from "@/components/common/PasswordRequirements";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import { resetPassword } from "@/services/auth.service";
import { validatePasswordStrength } from "@/utils/validation";

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const initialToken = searchParams.get("token") ?? "";

  const [token, setToken] = useState(initialToken);
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPasswordNote, setShowPasswordNote] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMessage(null);

    if (!token.trim()) {
      setError("A valid password reset token is required.");
      return;
    }
    const pwErr = validatePasswordStrength(newPassword);
    if (pwErr) {
      setShowPasswordNote(true);
      setError(pwErr);
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New password and confirm password do not match.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await resetPassword({
        token: token.trim(),
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setSuccessMessage(res.message);
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to reset password. The link may be invalid or expired."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <section className="flex min-h-[calc(100vh-4rem)] items-center justify-center px-6 pt-24 pb-16">
      <div className="w-full max-w-md border border-white/10 bg-[#0F0F11] p-8">
        <div className="mb-6 flex flex-col items-center gap-3 border-b border-white/[0.06] pb-6 text-center">
          <GrowthIndiaLogo size="lg" />
          <div className="growth-brand-rule h-[2px] w-24" aria-hidden="true" />
          <Badge variant="accent">RECOVERY // SET NEW PASSWORD</Badge>
        </div>
        <h1 className="text-center text-2xl font-light tracking-tight text-white">
          Create New Password
        </h1>
        <p className="mt-2 text-center text-sm font-light text-[#71717A]">
          All active workspace sessions will be revoked once your password is
          updated.
        </p>

        {successMessage && (
          <Alert variant="success" className="mt-5 space-y-3">
            <p>{successMessage}</p>
            <Link
              to="/login"
              className="inline-block font-mono-light text-[11px] uppercase tracking-[0.14em] text-white underline"
            >
              Proceed to Login
            </Link>
          </Alert>
        )}

        {error && (
          <Alert variant="error" className="mt-5">
            {error}
          </Alert>
        )}

        {!successMessage && (
          <form onSubmit={handleSubmit} className="mt-6 space-y-5" noValidate>
            {!initialToken && (
              <div className="space-y-2">
                <Label htmlFor="reset-token">Reset Token</Label>
                <Input
                  id="reset-token"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="Paste reset token"
                  required
                />
              </div>
            )}

            <div className="space-y-2">
              <Label htmlFor="reset-new-password">New Password</Label>
              <PasswordInput
                id="reset-new-password"
                autoComplete="new-password"
                value={newPassword}
                onFocus={() => setShowPasswordNote(true)}
                onChange={(e) => {
                  setNewPassword(e.target.value);
                  setShowPasswordNote(true);
                }}
                placeholder="Enter new password"
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="reset-confirm-password">Confirm New Password</Label>
              <PasswordInput
                id="reset-confirm-password"
                autoComplete="new-password"
                value={confirmPassword}
                onFocus={() => setShowPasswordNote(true)}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Repeat new password"
                required
              />
            </div>

            {(showPasswordNote || newPassword.length > 0) && (
              <PasswordRequirements
                password={newPassword}
                confirmPassword={confirmPassword}
              />
            )}

            <Button
              type="submit"
              variant="primary"
              className="w-full justify-center"
              disabled={isSubmitting}
            >
              {isSubmitting ? "Updating Password..." : "Update Password"}
            </Button>
          </form>
        )}
      </div>
    </section>
  );
}
