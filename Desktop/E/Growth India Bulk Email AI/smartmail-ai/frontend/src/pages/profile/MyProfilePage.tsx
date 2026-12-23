import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { PasswordRequirements } from "@/components/common/PasswordRequirements";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import { useAuth } from "@/contexts/AuthContext";
import {
  changeMyPassword,
  getMyProfile,
  updateMyProfile,
} from "@/services/user.service";
import type { UserProfile } from "@/types/auth";
import { validatePasswordStrength } from "@/utils/validation";

export function MyProfilePage() {
  const { updateUserSnapshot, logout } = useAuth();
  const navigate = useNavigate();

  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [fullName, setFullName] = useState("");
  const [companyName, setCompanyName] = useState("");

  const [profileSaving, setProfileSaving] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [profileSuccess, setProfileSuccess] = useState<string | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPasswordNote, setShowPasswordNote] = useState(false);
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [passwordSuccess, setPasswordSuccess] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    getMyProfile()
      .then((res) => {
        if (!active) return;
        setProfile(res);
        setFullName(res.full_name);
        setCompanyName(res.company_name ?? "");
      })
      .catch((err) => {
        if (active) {
          setProfileError(
            err instanceof Error ? err.message : "Failed to load profile."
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

  const handleProfileSave = async (e: FormEvent) => {
    e.preventDefault();
    setProfileError(null);
    setProfileSuccess(null);

    if (!fullName.trim()) {
      setProfileError("Full name cannot be blank.");
      return;
    }

    setProfileSaving(true);
    try {
      const updated = await updateMyProfile({
        full_name: fullName.trim(),
        company_name: companyName.trim() || null,
      });
      setProfile(updated);
      updateUserSnapshot(updated);
      setProfileSuccess("Profile updated successfully.");
    } catch (err) {
      setProfileError(
        err instanceof Error ? err.message : "Unable to update profile."
      );
    } finally {
      setProfileSaving(false);
    }
  };

  const handlePasswordChange = async (e: FormEvent) => {
    e.preventDefault();
    setPasswordError(null);
    setPasswordSuccess(null);

    if (!currentPassword || !newPassword) {
      setPasswordError("Please fill in your current and new passwords.");
      return;
    }
    const pwErr = validatePasswordStrength(newPassword);
    if (pwErr) {
      setShowPasswordNote(true);
      setPasswordError(pwErr);
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordError("New password and confirm password do not match.");
      return;
    }

    setPasswordSaving(true);
    try {
      const res = await changeMyPassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setPasswordSuccess(res.message);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      await logout();
      navigate("/login", {
        replace: true,
        state: { notice: res.message },
      });
    } catch (err) {
      setPasswordError(
        err instanceof Error ? err.message : "Unable to update password."
      );
    } finally {
      setPasswordSaving(false);
    }
  };

  return (
    <div className="space-y-8">
      <div className="border-b border-white/10 pb-6">
        <Badge variant="accent" className="mb-4">
          ACCOUNT // USER PROFILE
        </Badge>
        <h1 className="text-2xl font-light tracking-tight text-white sm:text-3xl">
          My Profile
        </h1>
        <p className="mt-2 text-sm font-light text-[#71717A]">
          Manage your personal account details and password security.
        </p>
      </div>

      {isLoading && (
        <div className="border border-white/10 bg-[#0F0F11] p-6 font-mono-light text-xs uppercase tracking-[0.14em] text-[#71717A]">
          Loading Profile...
        </div>
      )}

      {profile && !isLoading && (
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
          <div className="space-y-6 border border-white/10 bg-[#0F0F11] p-6 lg:col-span-6">
            <p className="font-mono-light text-[11px] uppercase tracking-[0.18em] text-[#71717A]">
              Personal Information
            </p>

            {profileError && <Alert variant="error">{profileError}</Alert>}
            {profileSuccess && <Alert variant="success">{profileSuccess}</Alert>}

            <form
              onSubmit={handleProfileSave}
              className="space-y-4"
              noValidate
            >
              <div className="space-y-2">
                <Label htmlFor="prof-full-name">Full Name</Label>
                <Input
                  id="prof-full-name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="prof-email">Email</Label>
                <Input id="prof-email" value={profile.email} disabled />
              </div>

              <div className="space-y-2">
                <Label htmlFor="prof-company">Company Name (Optional)</Label>
                <Input
                  id="prof-company"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  placeholder="Optional"
                />
              </div>

              <dl className="divide-y divide-white/[0.06] border-t border-white/[0.06] pt-2 text-xs font-light">
                <div className="flex justify-between py-2.5">
                  <dt className="text-[#71717A]">Account Created</dt>
                  <dd className="font-mono-light text-white">
                    {new Date(profile.created_at).toLocaleDateString()}
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-[#71717A]">Account Status</dt>
                  <dd>
                    <Badge variant={profile.status === "active" ? "ok" : "error"}>
                      {profile.status}
                    </Badge>
                  </dd>
                </div>
                <div className="flex justify-between py-2.5">
                  <dt className="text-[#71717A]">Workspace ID</dt>
                  <dd className="font-mono-light text-[11px] text-[#71717A]">
                    {profile.workspace_id}
                  </dd>
                </div>
              </dl>

              <Button type="submit" variant="primary" disabled={profileSaving}>
                {profileSaving ? "Saving..." : "Update Profile"}
              </Button>
            </form>
          </div>

          <div className="space-y-6 border border-white/10 bg-[#0F0F11] p-6 lg:col-span-6">
            <p className="font-mono-light text-[11px] uppercase tracking-[0.18em] text-[#71717A]">
              Change Password
            </p>

            {passwordError && <Alert variant="error">{passwordError}</Alert>}
            {passwordSuccess && (
              <Alert variant="success">{passwordSuccess}</Alert>
            )}

            <form
              onSubmit={handlePasswordChange}
              className="space-y-4"
              noValidate
            >
              <div className="space-y-2">
                <Label htmlFor="cp-current">Current Password</Label>
                <PasswordInput
                  id="cp-current"
                  autoComplete="current-password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  placeholder="Enter current password"
                  required
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="cp-new">New Password</Label>
                <PasswordInput
                  id="cp-new"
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
                <Label htmlFor="cp-confirm">Confirm New Password</Label>
                <PasswordInput
                  id="cp-confirm"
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

              <p className="text-xs font-light text-[#71717A]">
                Changing your password revokes all active refresh sessions and
                asks you to sign in again.
              </p>

              <Button type="submit" variant="outline" disabled={passwordSaving}>
                {passwordSaving ? "Updating Password..." : "Change Password"}
              </Button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
