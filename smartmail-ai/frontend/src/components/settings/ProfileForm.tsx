import { useEffect, useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/contexts/AuthContext";
import { getMyProfile, updateMyProfile } from "@/services/user.service";
import type { UserProfile } from "@/types/auth";

export function ProfileForm() {
  const { updateUserSnapshot } = useAuth();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [fullName, setFullName] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [timezone, setTimezone] = useState("UTC");

  useEffect(() => {
    let active = true;
    getMyProfile()
      .then((res) => {
        if (!active) return;
        setProfile(res);
        setFullName(res.full_name);
        setPhoneNumber(res.phone_number ?? "");
        setTimezone(res.timezone || "UTC");
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Unable to load user profile."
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

    if (!fullName.trim()) {
      setError("Full name cannot be blank.");
      return;
    }

    setIsSaving(true);
    try {
      const updated = await updateMyProfile({
        full_name: fullName.trim(),
        phone_number: phoneNumber.trim() || null,
        timezone: timezone.trim() || "UTC",
      });
      setProfile(updated);
      updateUserSnapshot(updated);
      setSuccess("Profile settings updated.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update profile."
      );
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return (
      <div className="h-48 animate-pulse border border-white/10 bg-[#0F0F11]" />
    );
  }

  return (
    <section className="border border-white/10 bg-[#0F0F11] p-6 space-y-5">
      <div className="border-b border-white/10 pb-4">
        <h2 className="text-base font-normal text-white">Profile Settings</h2>
        <p className="mt-1 text-xs font-light text-[#71717A]">
          Manage your personal account identity and regional timezone.
        </p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}
      {success && <Alert variant="success">{success}</Alert>}

      <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-4 md:grid-cols-2" noValidate>
        <div className="space-y-2">
          <Label htmlFor="settings-full-name">Full Name</Label>
          <Input
            id="settings-full-name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            required
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="settings-email">Email Address</Label>
          <Input id="settings-email" value={profile?.email ?? ""} disabled />
        </div>

        <div className="space-y-2">
          <Label htmlFor="settings-phone">Phone Number (Optional)</Label>
          <Input
            id="settings-phone"
            value={phoneNumber}
            onChange={(e) => setPhoneNumber(e.target.value)}
            placeholder="+91 9876543210"
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="settings-timezone">Timezone</Label>
          <Input
            id="settings-timezone"
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            placeholder="UTC or Asia/Kolkata"
          />
        </div>

        {profile && (
          <div className="md:col-span-2 text-xs font-light text-[#71717A]">
            Account Created:{" "}
            <span className="text-white">
              {new Date(profile.created_at).toLocaleDateString()}
            </span>
          </div>
        )}

        <div className="md:col-span-2 flex justify-end pt-2">
          <Button type="submit" variant="primary" disabled={isSaving}>
            {isSaving ? "Saving..." : "Save Profile"}
          </Button>
        </div>
      </form>
    </section>
  );
}
