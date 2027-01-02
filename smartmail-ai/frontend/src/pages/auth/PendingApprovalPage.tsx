import { useEffect, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Clock, LogOut, RefreshCw, ShieldAlert } from "lucide-react";

import { GrowthIndiaLogo } from "@/components/common/BrandMark";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { requestAdminApproval } from "@/services/auth.service";

export function PendingApprovalPage() {
  const {
    user,
    isAuthenticated,
    isSuperAdmin,
    isApproved,
    approvalStatus,
    isInitializing,
    refreshUserContext,
    logout,
  } = useAuth();
  const navigate = useNavigate();

  const [checking, setChecking] = useState(false);
  const [requesting, setRequesting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!isAuthenticated || isSuperAdmin || isApproved || approvalStatus !== "pending") {
      return;
    }
    const timer = window.setInterval(() => {
      void refreshUserContext().catch(() => {
        // Ignore transient poll errors; user can still click Check Status manually.
      });
    }, 10_000);
    return () => window.clearInterval(timer);
  }, [approvalStatus, isApproved, isAuthenticated, isSuperAdmin, refreshUserContext]);

  if (!isInitializing && !isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (!isInitializing && isSuperAdmin) {
    return <Navigate to="/admin/users" replace />;
  }

  if (!isInitializing && isApproved) {
    return <Navigate to="/dashboard" replace />;
  }

  const isRejected = approvalStatus === "rejected";

  const handleCheckStatus = async () => {
    setChecking(true);
    setError(null);
    setNotice(null);
    try {
      await refreshUserContext();
      setNotice("Checked latest approval status from the server.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to refresh approval status."
      );
    } finally {
      setChecking(false);
    }
  };

  const handleRequestAgain = async () => {
    setRequesting(true);
    setError(null);
    setNotice(null);
    try {
      await requestAdminApproval();
      await refreshUserContext();
      setNotice("A new approval request has been sent to the Platform Admin.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to submit approval request."
      );
    } finally {
      setRequesting(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <section className="flex min-h-[calc(100vh-4rem)] items-center justify-center px-6 pt-24 pb-16">
      <div className="w-full max-w-lg border border-white/10 bg-[#0F0F11] p-8">
        <div className="mb-6 flex flex-col items-center gap-3 border-b border-white/[0.06] pb-6 text-center">
          <GrowthIndiaLogo size="md" />
          <div className="growth-brand-rule h-[2px] w-20" aria-hidden="true" />
        </div>
        <div className="flex items-center justify-between gap-3">
          <Badge variant={isRejected ? "error" : "accent"}>
            {isRejected
              ? "ACCESS // APPROVAL DECLINED"
              : "ACCESS // PENDING ADMIN APPROVAL"}
          </Badge>
          {isRejected ? (
            <ShieldAlert className="h-5 w-5 text-rose-400" />
          ) : (
            <Clock className="h-5 w-5 text-[#0898A8]" />
          )}
        </div>

        <h1 className="mt-5 text-2xl font-light tracking-tight text-white">
          {isRejected
            ? "Admin Approval Declined"
            : "Waiting for Admin Approval"}
        </h1>

        <p className="mt-2 text-sm font-light leading-relaxed text-[#A1A1AA]">
          {isRejected
            ? "Your access request was declined by the Platform Admin. Workspace features remain locked until an administrator approves your account."
            : "Your login approval request has been sent to the Platform Admin. You will be able to access SmartMail AI features as soon as the admin approves your account."}
        </p>

        {error && (
          <Alert variant="error" className="mt-5">
            {error}
          </Alert>
        )}

        {notice && (
          <Alert variant="success" className="mt-5">
            {notice}
          </Alert>
        )}

        {user && (
          <dl className="mt-6 divide-y divide-white/[0.06] border border-white/10 bg-[#0A0A0A] px-4 text-xs font-light">
            <div className="flex justify-between gap-4 py-3">
              <dt className="text-[#71717A]">Account</dt>
              <dd className="text-right text-white">{user.full_name}</dd>
            </div>
            <div className="flex justify-between gap-4 py-3">
              <dt className="text-[#71717A]">Email</dt>
              <dd className="text-right font-mono-light text-[#D4D4D8]">
                {user.email}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-4 py-3">
              <dt className="text-[#71717A]">Approval Status</dt>
              <dd>
                <Badge variant={isRejected ? "error" : "accent"}>
                  {isRejected ? "Rejected" : "Pending Approval"}
                </Badge>
              </dd>
            </div>
            {user.approval_requested_at && (
              <div className="flex justify-between gap-4 py-3">
                <dt className="text-[#71717A]">Requested At</dt>
                <dd className="text-right font-mono-light text-[#D4D4D8]">
                  {new Date(user.approval_requested_at).toLocaleString()}
                </dd>
              </div>
            )}
            {user.approval_note && (
              <div className="flex justify-between gap-4 py-3">
                <dt className="text-[#71717A]">Admin Note</dt>
                <dd className="text-right text-rose-300">
                  {user.approval_note}
                </dd>
              </div>
            )}
          </dl>
        )}

        <div className="mt-6 flex flex-col gap-3 sm:flex-row">
          <Button
            type="button"
            variant="primary"
            className="flex-1 justify-center gap-2"
            onClick={() => void handleCheckStatus()}
            disabled={checking || requesting}
          >
            <RefreshCw className={`h-4 w-4 ${checking ? "animate-spin" : ""}`} />
            {checking ? "Checking..." : "Check Approval Status"}
          </Button>

          {isRejected && (
            <Button
              type="button"
              variant="outline"
              className="flex-1 justify-center"
              onClick={() => void handleRequestAgain()}
              disabled={checking || requesting}
            >
              {requesting ? "Submitting..." : "Request Approval Again"}
            </Button>
          )}

          <Button
            type="button"
            variant="outline"
            className="justify-center gap-2"
            onClick={() => void handleLogout()}
          >
            <LogOut className="h-4 w-4" />
            Logout
          </Button>
        </div>
      </div>
    </section>
  );
}
