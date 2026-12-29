import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import { useAuth } from "@/contexts/AuthContext";
import { deleteMyAccount } from "@/services/settings.service";

export function AccountDeletionDialog() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [isDeleting, setIsDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user?.account_type === "super_admin") {
    return null;
  }

  const handleDelete = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!password) {
      setError("Please enter your current password to confirm.");
      return;
    }
    if (confirmText.trim() !== "DELETE") {
      setError('Type "DELETE" exactly to confirm account deletion.');
      return;
    }

    setIsDeleting(true);
    try {
      const res = await deleteMyAccount({
        current_password: password,
        confirmation_text: "DELETE",
      });
      await logout();
      navigate("/login", { replace: true, state: { notice: res.message } });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to delete account."
      );
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <section className="border border-rose-500/30 bg-[#0F0F11] p-6 space-y-4">
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
        <div>
          <h2 className="text-base font-normal text-white">Delete Account</h2>
          <p className="mt-1 text-xs font-light text-[#A1A1AA]">
            Permanently revokes all sessions, wipes all connected Gmail/Outlook/SMTP
            credentials, soft-deletes workspace documents and email history, and
            anonymizes your personal account data. This action cannot be undone.
          </p>
        </div>
      </div>

      {!open ? (
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setOpen(true)}
          className="border-rose-500/50 text-rose-300 hover:bg-rose-500/10"
        >
          Delete My Account
        </Button>
      ) : (
        <form onSubmit={handleDelete} className="max-w-md space-y-4 border-t border-rose-500/20 pt-4">
          {error && <Alert variant="error">{error}</Alert>}

          <div className="space-y-2">
            <Label htmlFor="del-password">Current Password</Label>
            <PasswordInput
              id="del-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="del-confirm">Type DELETE to confirm</Label>
            <Input
              id="del-confirm"
              value={confirmText}
              onChange={(e) => setConfirmText(e.target.value)}
              placeholder="DELETE"
              required
            />
          </div>

          <div className="flex items-center gap-3">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isDeleting}
              onClick={() => {
                setOpen(false);
                setError(null);
              }}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={isDeleting}
              className="border-rose-500 bg-rose-600 hover:bg-rose-500"
            >
              {isDeleting ? "Deleting..." : "Permanently Delete Account"}
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}
