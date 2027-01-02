import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";

import { GrowthIndiaLogo } from "@/components/common/BrandMark";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/ui/password-input";
import { useAuth } from "@/contexts/AuthContext";

export function LoginPage() {
  const { login, isAuthenticated, isSuperAdmin, isApproved, isInitializing } =
    useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const rawFrom = (
    location.state as {
      from?: { pathname?: string; search?: string; hash?: string };
    } | null
  )?.from;
  const candidateFrom = rawFrom?.pathname
    ? `${rawFrom.pathname}${rawFrom.search ?? ""}${rawFrom.hash ?? ""}`
    : null;
  const fromPath =
    candidateFrom &&
    candidateFrom.startsWith("/") &&
    !candidateFrom.startsWith("//")
      ? candidateFrom
      : null;
  const notice = (location.state as { notice?: string } | null)?.notice || null;

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!isInitializing && isAuthenticated) {
    const target = isSuperAdmin
      ? "/admin/users"
      : isApproved
        ? fromPath || "/dashboard"
        : "/pending-approval";
    return <Navigate to={target} replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!email.trim() || !password) {
      setError("Please enter both your email address and password.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await login({
        email: email.trim(),
        password,
        remember_me: rememberMe,
      });
      const destination =
        res.user.account_type === "super_admin"
          ? "/admin/users"
          : res.user.approval_status === "approved"
            ? fromPath || "/dashboard"
            : "/pending-approval";
      navigate(destination, { replace: true });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Sign in failed. Please check your credentials."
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
          <Badge variant="accent">AUTH // WORKSPACE LOGIN</Badge>
        </div>
        <h1 className="text-center text-2xl font-light tracking-tight text-white">
          Sign In to SmartMail AI
        </h1>
        <p className="mt-2 text-center text-sm font-light text-[#71717A]">
          Access your isolated SmartMail AI workspace.
        </p>

        {notice && (
          <Alert variant="success" className="mt-5">
            {notice}
          </Alert>
        )}

        {error && (
          <Alert variant="error" className="mt-5">
            {error}
          </Alert>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-5" noValidate>
          <div className="space-y-2">
            <Label htmlFor="login-email">Email</Label>
            <Input
              id="login-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@example.com"
              required
            />
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label htmlFor="login-password">Password</Label>
              <Link
                to="/forgot-password"
                className="font-mono-light text-[11px] text-[#0898A8] hover:underline"
              >
                Forgot Password?
              </Link>
            </div>
            <PasswordInput
              id="login-password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              required
            />
          </div>

          <label className="flex cursor-pointer items-center gap-2.5 text-xs font-light text-[#71717A]">
            <input
              type="checkbox"
              checked={rememberMe}
              onChange={(e) => setRememberMe(e.target.checked)}
              className="h-4 w-4 border border-white/20 bg-[#0A0A0A] accent-[#0898A8]"
            />
            <span>Remember me on this browser</span>
          </label>

          <Button
            type="submit"
            variant="primary"
            className="w-full justify-center"
            disabled={isSubmitting}
          >
            {isSubmitting ? "Signing In..." : "Sign In"}
          </Button>
        </form>

        <div className="mt-6 space-y-2 border-t border-white/[0.06] pt-6 text-center text-xs font-light text-[#71717A]">
          <p>
            Need an account?{" "}
            <Link to="/register" className="text-white hover:text-[#0898A8]">
              Create Your Workspace
            </Link>
          </p>
          <p>
            <Link to="/admin/login" className="font-mono-light text-[11px] text-[#71717A] hover:text-white">
              Platform Admin Access
            </Link>
          </p>
        </div>
      </div>
    </section>
  );
}
