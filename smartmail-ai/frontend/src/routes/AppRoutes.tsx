import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import { ProtectedRoute } from "@/components/common/ProtectedRoute";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { PublicLayout } from "@/layouts/PublicLayout";
import { AdminActivityPage } from "@/pages/admin/AdminActivityPage";
import { AdminLoginPage } from "@/pages/admin/AdminLoginPage";
import { AdminUsersPage } from "@/pages/admin/AdminUsersPage";
import { ForgotPasswordPage } from "@/pages/auth/ForgotPasswordPage";
import { LoginPage } from "@/pages/auth/LoginPage";
import { PendingApprovalPage } from "@/pages/auth/PendingApprovalPage";
import { RegisterPage } from "@/pages/auth/RegisterPage";
import { ResetPasswordPage } from "@/pages/auth/ResetPasswordPage";
import { ComposePage } from "@/pages/compose/ComposePage";
import { DashboardPage } from "@/pages/dashboard/DashboardPage";
import { DocumentsPage } from "@/pages/documents/DocumentsPage";
import { HistoryPage } from "@/pages/history/HistoryPage";
import { LandingPage } from "@/pages/landing/LandingPage";
import { MyProfilePage } from "@/pages/profile/MyProfilePage";
import { SettingsPage } from "@/pages/settings/SettingsPage";

export function AppRoutes() {
  const location = useLocation();

  // Normalize trailing slashes on non-root paths to keep URLs canonical.
  const hasTrailingSlash =
    location.pathname.length > 1 && location.pathname.endsWith("/");
  const canonicalPathname = hasTrailingSlash
    ? location.pathname.replace(/\/+$/, "") || "/"
    : location.pathname;

  useEffect(() => {
    if (location.hash) {
      return;
    }
    try {
      window.scrollTo?.({ top: 0, left: 0, behavior: "auto" });
    } catch {
      // Ignore in non-browser test environments that stub window.scrollTo.
    }
  }, [canonicalPathname, location.hash]);

  if (hasTrailingSlash) {
    return (
      <Navigate
        to={`${canonicalPathname}${location.search}${location.hash}`}
        replace
      />
    );
  }

  return (
    <Routes>
      {/* Public Routes */}
      <Route
        path="/"
        element={
          <PublicLayout>
            <LandingPage />
          </PublicLayout>
        }
      />
      <Route
        path="/login"
        element={
          <PublicLayout>
            <LoginPage />
          </PublicLayout>
        }
      />
      <Route
        path="/register"
        element={
          <PublicLayout>
            <RegisterPage />
          </PublicLayout>
        }
      />
      <Route
        path="/forgot-password"
        element={
          <PublicLayout>
            <ForgotPasswordPage />
          </PublicLayout>
        }
      />
      <Route
        path="/reset-password"
        element={
          <PublicLayout>
            <ResetPasswordPage />
          </PublicLayout>
        }
      />
      <Route
        path="/admin/login"
        element={
          <PublicLayout>
            <AdminLoginPage />
          </PublicLayout>
        }
      />
      <Route
        path="/pending-approval"
        element={
          <ProtectedRoute allowPending>
            <PublicLayout>
              <PendingApprovalPage />
            </PublicLayout>
          </ProtectedRoute>
        }
      />

      {/* Protected User Workspace Routes */}
      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <DashboardLayout>
              <DashboardPage />
            </DashboardLayout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/profile"
        element={
          <ProtectedRoute>
            <DashboardLayout>
              <MyProfilePage />
            </DashboardLayout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/assistant"
        element={<Navigate to="/compose?ai=1" replace />}
      />
      <Route
        path="/compose"
        element={
          <ProtectedRoute>
            <DashboardLayout>
              <ComposePage />
            </DashboardLayout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/documents"
        element={
          <ProtectedRoute>
            <DashboardLayout>
              <DocumentsPage />
            </DashboardLayout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/history"
        element={
          <ProtectedRoute>
            <DashboardLayout>
              <HistoryPage />
            </DashboardLayout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/settings"
        element={
          <ProtectedRoute>
            <DashboardLayout>
              <SettingsPage />
            </DashboardLayout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/settings/email-accounts"
        element={
          <ProtectedRoute>
            <DashboardLayout>
              <SettingsPage />
            </DashboardLayout>
          </ProtectedRoute>
        }
      />

      {/* Protected Platform Super Admin Routes */}
      <Route path="/admin" element={<Navigate to="/admin/users" replace />} />
      <Route
        path="/admin/users"
        element={
          <ProtectedRoute requireSuperAdmin>
            <DashboardLayout>
              <AdminUsersPage />
            </DashboardLayout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/activity"
        element={
          <ProtectedRoute requireSuperAdmin>
            <DashboardLayout>
              <AdminActivityPage />
            </DashboardLayout>
          </ProtectedRoute>
        }
      />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
