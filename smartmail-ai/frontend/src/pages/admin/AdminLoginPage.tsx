import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { GrowthIndiaLogo } from "@/components/common/BrandMark";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import { useAuth } from "@/contexts/AuthContext";

export function AdminLoginPage() {
  const { login, logout, isAuthenticated, isSuperAdmin, isInitializing } =
    useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!isInitializing && isAuthenticated && isSuperAdmin) {
    return <Navigate to="/admin/users" replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!email.trim() || !password) {
      setError("Please enter your Super Admin email and password.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await login({
        email: email.trim(),
        password,
        remember_me: false,
      });
      if (res.user.account_type !== "super_admin") {
        await logout();
        setError(
          "This portal is restricted strictly to the Platform Super Admin account."
        );
        return;
      }
      navigate("/admin/users", { replace: true });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Super Admin authentication failed."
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
          <Badge variant="accent">PLATFORM // SUPER ADMIN ACCESS</Badge>
        </div>
        <h1 className="text-center text-2xl font-light tracking-tight text-white">
          Platform Super Admin
        </h1>
        <p className="mt-2 text-center text-sm font-light text-[#71717A]">
          Restricted access for global platform user administration.
        </p>

        {error && (
          <Alert variant="error" className="mt-5">
            {error}
          </Alert>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-5" noValidate>
          <div className="space-y-2">
            <Label htmlFor="admin-email">Super Admin Email</Label>
            <Input
              id="admin-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@growthindia.co"
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="admin-password">Password</Label>
            <PasswordInput
              id="admin-password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              required
            />
          </div>

          <Button
            type="submit"
            variant="primary"
            className="w-full justify-center"
            disabled={isSubmitting}
          >
            {isSubmitting ? "Verifying..." : "Sign In to Platform Admin"}
          </Button>
        </form>

        <div className="mt-6 border-t border-white/[0.06] pt-6 text-center text-xs font-light text-[#71717A]">
          <Link to="/login" className="hover:text-white">
            Return to Standard User Login
          </Link>
        </div>
      </div>
    </section>
  );
}
