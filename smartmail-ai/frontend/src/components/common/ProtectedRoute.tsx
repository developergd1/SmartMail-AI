import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";

interface ProtectedRouteProps {
  children: ReactNode;
  requireSuperAdmin?: boolean;
  allowPending?: boolean;
}

export function ProtectedRoute({
  children,
  requireSuperAdmin = false,
  allowPending = false,
}: ProtectedRouteProps) {
  const { isAuthenticated, isSuperAdmin, isApproved, isInitializing } =
    useAuth();
  const location = useLocation();

  if (isInitializing) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0A0A0A] px-6 text-white">
        <div className="border border-white/10 bg-[#0F0F11] px-6 py-4 font-mono-light text-xs uppercase tracking-[0.18em] text-[#71717A]">
          Verifying Session...
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <Navigate
        to={requireSuperAdmin ? "/admin/login" : "/login"}
        replace
        state={{ from: location }}
      />
    );
  }

  if (requireSuperAdmin && !isSuperAdmin) {
    return (
      <div className="border border-white/10 bg-[#0F0F11] p-8">
        <p className="font-mono-light text-[11px] uppercase tracking-[0.18em] text-rose-400">
          403 // Platform Super Admin Only
        </p>
        <h1 className="mt-3 text-2xl font-light text-white">
          Access Restricted
        </h1>
        <p className="mt-2 max-w-lg text-sm font-light text-[#71717A]">
          Platform administration is strictly limited to the global Super Admin
          account.
        </p>
        <div className="mt-6">
          <Button asChild variant="outline" size="sm">
            <Link to={isApproved ? "/dashboard" : "/pending-approval"}>
              {isApproved ? "Return to Dashboard" : "View Approval Status"}
            </Link>
          </Button>
        </div>
      </div>
    );
  }

  if (!requireSuperAdmin && isSuperAdmin) {
    return <Navigate to="/admin/users" replace />;
  }

  if (!requireSuperAdmin && !allowPending && !isApproved) {
    return <Navigate to="/pending-approval" replace />;
  }

  return <>{children}</>;
}
