import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { GrowthIndiaLogo } from "@/components/common/BrandMark";
import { PasswordRequirements } from "@/components/common/PasswordRequirements";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import { useAuth } from "@/contexts/AuthContext";
import {
  validateEmailFormat,
  validatePasswordStrength,
} from "@/utils/validation";

export function RegisterPage() {
  const { register, isAuthenticated, isSuperAdmin, isApproved, isInitializing } =
    useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPasswordNote, setShowPasswordNote] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!isInitializing && isAuthenticated) {
    const target = isSuperAdmin
      ? "/admin/users"
      : isApproved
        ? "/dashboard"
        : "/pending-approval";
    return <Navigate to={target} replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!fullName.trim()) {
      setError("Full name is required.");
      return;
    }

    const emailErr = validateEmailFormat(email);
    if (emailErr) {
      setError(emailErr);
      return;
    }

    const pwErr = validatePasswordStrength(password);
    if (pwErr) {
      setShowPasswordNote(true);
      setError(pwErr);
      return;
    }

    if (password !== confirmPassword) {
      setError("Password and confirm password do not match.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await register({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
        company_name: companyName.trim() || undefined,
      });
      navigate(
        res.user.approval_status === "approved"
          ? "/dashboard"
          : "/pending-approval",
        { replace: true }
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Registration failed. Please check your details."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <section className="flex min-h-[calc(100vh-4rem)] items-center justify-center px-6 pt-28 pb-16">
      <div className="w-full max-w-lg border border-white/10 bg-[#0F0F11] p-8 sm:p-10">
        <div className="mb-6 flex flex-col items-center gap-3 border-b border-white/[0.06] pb-6 text-center">
          <GrowthIndiaLogo size="lg" />
          <div className="growth-brand-rule h-[2px] w-24" aria-hidden="true" />
          <Badge variant="accent">ACCOUNT // CREATE WORKSPACE</Badge>
        </div>
        <h1 className="text-center text-2xl font-light tracking-tight text-white sm:text-3xl">
          Create Your SmartMail AI Account
        </h1>
        <p className="mt-2 text-center text-sm font-light text-[#71717A]">
          Every account receives an independent, isolated workspace.
        </p>

        {error && (
          <Alert variant="error" className="mt-6">
            {error}
          </Alert>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-5" noValidate>
          <div className="space-y-2">
            <Label htmlFor="reg-full-name">Full Name</Label>
            <Input
              id="reg-full-name"
              autoComplete="name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Aarav Sharma"
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="reg-email">Email</Label>
            <Input
              id="reg-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="aarav@example.com"
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="reg-company-name">Company Name (Optional)</Label>
            <Input
              id="reg-company-name"
              autoComplete="organization"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              placeholder="Optional organization or studio name"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="reg-password">Password</Label>
              <PasswordInput
                id="reg-password"
                autoComplete="new-password"
                value={password}
                onFocus={() => setShowPasswordNote(true)}
                onChange={(e) => {
                  setPassword(e.target.value);
                  setShowPasswordNote(true);
                }}
                placeholder="Enter password"
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="reg-confirm-password">Confirm Password</Label>
              <PasswordInput
                id="reg-confirm-password"
                autoComplete="new-password"
                value={confirmPassword}
                onFocus={() => setShowPasswordNote(true)}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Repeat password"
                required
              />
            </div>
          </div>

          {(showPasswordNote || password.length > 0) && (
            <PasswordRequirements
              password={password}
              confirmPassword={confirmPassword}
            />
          )}

          <Button
            type="submit"
            variant="primary"
            className="w-full justify-center"
            disabled={isSubmitting}
          >
            {isSubmitting ? "Creating Account..." : "Create Workspace"}
          </Button>
        </form>

        <div className="mt-6 border-t border-white/[0.06] pt-6 text-center text-xs font-light text-[#71717A]">
          Already have an account?{" "}
          <Link to="/login" className="text-white hover:text-[#0898A8]">
            Sign In
          </Link>
        </div>
      </div>
    </section>
  );
}
