import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { requestPasswordReset } from "@/services/auth.service";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMessage(null);

    if (!email.trim()) {
      setError("Please enter your registered email address.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await requestPasswordReset({ email: email.trim() });
      setSuccessMessage(res.message);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to process password reset request."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <section className="flex min-h-[calc(100vh-4rem)] items-center justify-center px-6 pt-24 pb-16">
      <div className="w-full max-w-md border border-white/10 bg-[#0F0F11] p-8">
        <Badge variant="accent" className="mb-5">
          RECOVERY // FORGOT PASSWORD
        </Badge>
        <h1 className="text-2xl font-light tracking-tight text-white">
          Reset Your Password
        </h1>
        <p className="mt-2 text-sm font-light text-[#71717A]">
          Enter your registered work email to receive a single-use password
          reset link.
        </p>

        {successMessage && (
          <Alert variant="success" className="mt-5">
            {successMessage}
          </Alert>
        )}

        {error && (
          <Alert variant="error" className="mt-5">
            {error}
          </Alert>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-5" noValidate>
          <div className="space-y-2">
            <Label htmlFor="forgot-email">Registered Email</Label>
            <Input
              id="forgot-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              required
            />
          </div>

          <Button
            type="submit"
            variant="primary"
            className="w-full justify-center"
            disabled={isSubmitting}
          >
            {isSubmitting ? "Submitting Request..." : "Send Reset Link"}
          </Button>
        </form>

        <div className="mt-6 border-t border-white/[0.06] pt-6 text-center text-xs font-light text-[#71717A]">
          Remembered your password?{" "}
          <Link to="/login" className="text-white hover:text-[#6366F1]">
            Return to Sign In
          </Link>
        </div>
      </div>
    </section>
  );
}
