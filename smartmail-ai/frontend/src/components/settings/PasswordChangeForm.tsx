import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { PasswordRequirements } from "@/components/common/PasswordRequirements";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import { useAuth } from "@/contexts/AuthContext";
import { revokeAllMySessions } from "@/services/settings.service";
import { changeMyPassword } from "@/services/user.service";
import { validatePasswordStrength } from "@/utils/validation";

export function PasswordChangeForm() {
  const { logout } = useAuth();
  const navigate = useNavigate();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNote, setShowNote] = useState(false);
  const [saving, setSaving] = useState(false);
  const [revoking, setRevoking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);

    if (!currentPassword || !newPassword) {
      setError("Please enter your current and new passwords.");
      return;
    }
    const pwErr = validatePasswordStrength(newPassword);
    if (pwErr) {
      setShowNote(true);
      setError(pwErr);
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New password and confirm password do not match.");
      return;
    }

    setSaving(true);
    try {
      const res = await changeMyPassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setSuccess(res.message);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      await logout();
      navigate("/login", { replace: true, state: { notice: res.message } });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to update password."
      );
    } finally {
      setSaving(false);
    }
  };

  const handleRevokeAll = async () => {
    setError(null);
    setSuccess(null);
    setRevoking(true);
    try {
      const res = await revokeAllMySessions();
      await logout();
      navigate("/login", { replace: true, state: { notice: res.message } });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to revoke active sessions."
      );
    } finally {
      setRevoking(false);
    }
  };

  return (
    <section className="border border-white/10 bg-[#0F0F11] p-6 space-y-6">
      <div className="border-b border-white/10 pb-4">
        <h2 className="text-base font-normal text-white">
          Password & Session Security
        </h2>
        <p className="mt-1 text-xs font-light text-[#71717A]">
          Changing your password revokes all active refresh sessions across
          browsers.
        </p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}
      {success && <Alert variant="success">{success}</Alert>}

      <form onSubmit={handleSubmit} className="max-w-md space-y-4" noValidate>
        <div className="space-y-2">
          <Label htmlFor="sec-current-pw">Current Password</Label>
          <PasswordInput
            id="sec-current-pw"
            autoComplete="current-password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            required
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="sec-new-pw">New Password</Label>
          <PasswordInput
            id="sec-new-pw"
            autoComplete="new-password"
            value={newPassword}
            onFocus={() => setShowNote(true)}
            onChange={(e) => {
              setNewPassword(e.target.value);
              if (e.target.value) setShowNote(true);
            }}
            required
          />
          {showNote && <PasswordRequirements password={newPassword} />}
        </div>

        <div className="space-y-2">
          <Label htmlFor="sec-confirm-pw">Confirm New Password</Label>
          <PasswordInput
            id="sec-confirm-pw"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            required
          />
        </div>

        <div className="flex flex-wrap items-center gap-3 pt-2">
          <Button type="submit" variant="primary" disabled={saving}>
            {saving ? "Updating..." : "Change Password"}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={revoking}
            onClick={() => void handleRevokeAll()}
          >
            {revoking ? "Revoking..." : "Sign Out All Sessions"}
          </Button>
        </div>
      </form>
    </section>
  );
}
