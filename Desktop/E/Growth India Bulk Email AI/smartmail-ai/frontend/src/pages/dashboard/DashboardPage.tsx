import { Link } from "react-router-dom";
import { FileText, Shield } from "lucide-react";

import { ConnectedAccountsSection } from "@/components/dashboard/ConnectedAccountsSection";
import { RecentActivitySection } from "@/components/dashboard/RecentActivitySection";
import { StatsCardsGrid } from "@/components/dashboard/StatsCardsGrid";
import { WelcomeBanner } from "@/components/dashboard/WelcomeBanner";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { useDashboardData } from "@/hooks/useDashboardData";

export function DashboardPage() {
  const { user, isSuperAdmin } = useAuth();
  const {
    overview,
    accounts,
    activity,
    refreshOverview,
    refreshAccounts,
    fetchActivityPage,
    refreshAll,
  } = useDashboardData();

  const isRefreshingAny =
    overview.isLoading || accounts.isLoading || activity.isLoading;

  return (
    <div className="space-y-6">
      <WelcomeBanner
        userName={user?.full_name ?? "User"}
        onRefresh={() => void refreshAll()}
        isRefreshing={isRefreshingAny}
      />

      {isSuperAdmin && (
        <div className="flex flex-col justify-between gap-3 border border-[#6366F1]/40 bg-[#6366F1]/10 px-5 py-4 sm:flex-row sm:items-center">
          <div className="flex items-center gap-3">
            <Shield className="h-4 w-4 shrink-0 text-[#6366F1]" />
            <p className="text-xs font-light text-white">
              Signed in with global Platform Super Admin access.
            </p>
          </div>
          <Button asChild variant="outline" size="sm">
            <Link to="/admin/users">Manage Platform Users</Link>
          </Button>
        </div>
      )}

      <StatsCardsGrid
        statistics={overview.data}
        isLoading={overview.isLoading}
        error={overview.error}
        onRetry={() => void refreshOverview()}
      />

      {overview.data?.stored_documents && (
        <div className="flex flex-col justify-between gap-3 border border-white/10 bg-[#0F0F11] px-5 py-4 sm:flex-row sm:items-center">
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center border border-white/10 bg-[#18181B]">
              <FileText className="h-4 w-4 text-[#6366F1]" />
            </span>
            <div>
              <p className="font-mono-light text-[11px] uppercase tracking-[0.16em] text-[#71717A]">
                Workspace Document Library
              </p>
              <p className="mt-0.5 text-sm font-light text-white">
                {overview.data.stored_documents.available &&
                overview.data.stored_documents.value !== null
                  ? `${overview.data.stored_documents.value} available ${
                      overview.data.stored_documents.value === 1
                        ? "document"
                        : "documents"
                    } stored securely`
                  : "Not available yet"}
              </p>
            </div>
          </div>
          <Button asChild variant="outline" size="sm">
            <Link to="/documents">Manage Documents</Link>
          </Button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ConnectedAccountsSection
          accounts={accounts.data}
          isLoading={accounts.isLoading}
          error={accounts.error}
          onRetry={() => void refreshAccounts()}
        />

        <RecentActivitySection
          activity={activity.data}
          isLoading={activity.isLoading}
          error={activity.error}
          onRetry={() => void fetchActivityPage(0)}
          onPageChange={(offset) => void fetchActivityPage(offset)}
        />
      </div>
    </div>
  );
}
