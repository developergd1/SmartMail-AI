import { useEffect, useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { getMyProfile, updateMyProfile } from "@/services/user.service";
import type { UserPreferences } from "@/types/auth";

export function AccountPreferencesForm() {
  const [prefs, setPrefs] = useState<UserPreferences>({
    email_notifications: true,
    send_confirmation_required: true,
    default_body_type: "text",
  });
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getMyProfile()
      .then((res) => {
        if (active && res.preferences) {
          setPrefs(res.preferences);
        }
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Unable to load preferences."
          );
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setIsSaving(true);
    try {
      const updated = await updateMyProfile({ preferences: prefs });
      if (updated.preferences) {
        setPrefs(updated.preferences);
      }
      setSuccess("Account preferences saved.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to save preferences."
      );
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return (
      <div className="h-40 animate-pulse border border-white/10 bg-[#0F0F11]" />
    );
  }

  return (
    <section className="border border-white/10 bg-[#0F0F11] p-6 space-y-5">
      <div className="border-b border-white/10 pb-4">
        <h2 className="text-base font-normal text-white">
          Account Preferences
        </h2>
        <p className="mt-1 text-xs font-light text-[#71717A]">
          Configure composer defaults and security notifications for your
          account.
        </p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}
      {success && <Alert variant="success">{success}</Alert>}

      <form onSubmit={handleSubmit} className="space-y-4 max-w-lg">
        <label className="flex items-center justify-between gap-4 border border-white/10 bg-[#0A0A0A] px-4 py-3 text-xs">
          <span className="text-white">
            Require confirmation modal before sending emails
          </span>
          <input
            type="checkbox"
            checked={prefs.send_confirmation_required}
            onChange={(e) =>
              setPrefs((p) => ({
                ...p,
                send_confirmation_required: e.target.checked,
              }))
            }
            className="h-4 w-4 accent-[#6366F1]"
          />
        </label>

        <label className="flex items-center justify-between gap-4 border border-white/10 bg-[#0A0A0A] px-4 py-3 text-xs">
          <span className="text-white">
            Security & email delivery failure alerts
          </span>
          <input
            type="checkbox"
            checked={prefs.email_notifications}
            onChange={(e) =>
              setPrefs((p) => ({
                ...p,
                email_notifications: e.target.checked,
              }))
            }
            className="h-4 w-4 accent-[#6366F1]"
          />
        </label>

        <div className="space-y-2">
          <Label htmlFor="pref-body-type">Default Composer Body Format</Label>
          <select
            id="pref-body-type"
            value={prefs.default_body_type}
            onChange={(e) =>
              setPrefs((p) => ({
                ...p,
                default_body_type: e.target.value as "html" | "text",
              }))
            }
            className="h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-xs font-light text-white focus:border-[#6366F1] focus:outline-none"
          >
            <option value="text">Plain Text</option>
            <option value="html">HTML (Optional)</option>
          </select>
        </div>

        <Button type="submit" variant="primary" disabled={isSaving}>
          {isSaving ? "Saving..." : "Save Preferences"}
        </Button>
      </form>
    </section>
  );
}
