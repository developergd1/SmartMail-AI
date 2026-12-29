import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Activity, RefreshCw } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  listPlatformActivity,
  listPlatformUsers,
} from "@/services/admin.service";
import type { AdminActivityItem, AdminUserRecord } from "@/types/auth";

const ACTIVITY_TYPE_FILTERS: Array<{ value: string; label: string }> = [
  { value: "", label: "All Activity Types" },
  { value: "user_logged_in", label: "User Sign-Ins" },
  { value: "user_registered", label: "Registrations" },
  { value: "approval_requested", label: "Approval Requests" },
  { value: "email_sent", label: "Emails Sent" },
  { value: "email_scheduled", label: "Emails Scheduled" },
  { value: "draft_saved", label: "Drafts Saved" },
  { value: "ai_generate", label: "AI Drafts Generated" },
  { value: "ai_rewrite", label: "AI Rewrites" },
  { value: "document_uploaded", label: "Documents Uploaded" },
  { value: "document_deleted", label: "Documents Deleted" },
  { value: "email_account_connected", label: "Email Accounts Connected" },
  { value: "email_account_disconnected", label: "Email Accounts Disconnected" },
  { value: "profile_updated", label: "Profile / Settings Updates" },
];

function formatActivityBadge(activityType: string): {
  label: string;
  variant: "accent" | "ok" | "error" | "neutral";
} {
  if (activityType.startsWith("email_sent") || activityType === "email_scheduled") {
    return { label: activityType.replace(/_/g, " "), variant: "ok" };
  }
  if (activityType.startsWith("ai_")) {
    return { label: activityType.replace(/_/g, " "), variant: "accent" };
  }
  if (
    activityType === "document_deleted" ||
    activityType === "email_account_disconnected"
  ) {
    return { label: activityType.replace(/_/g, " "), variant: "error" };
  }
  return { label: activityType.replace(/_/g, " "), variant: "neutral" };
}

export function AdminActivityPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlUserId = searchParams.get("user_id") ?? "";

  const [users, setUsers] = useState<AdminUserRecord[]>([]);
  const [items, setItems] = useState<AdminActivityItem[]>([]);
  const [total, setTotal] = useState(0);
  const [selectedUserId, setSelectedUserId] = useState(urlUserId);
  const [selectedType, setSelectedType] = useState("");
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedUserId(urlUserId);
  }, [urlUserId]);

  const loadData = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [usersList, feed] = await Promise.all([
        listPlatformUsers(),
        listPlatformActivity({
          user_id: selectedUserId || undefined,
          activity_type: selectedType || undefined,
          limit: 100,
        }),
      ]);
      setUsers(usersList.filter((u) => u.account_type !== "super_admin"));
      setItems(feed.items);
      setTotal(feed.total);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load user activity."
      );
    } finally {
      setIsLoading(false);
    }
  }, [selectedType, selectedUserId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (!autoRefresh) return;
    const timer = window.setInterval(() => {
      void loadData();
    }, 15_000);
    return () => window.clearInterval(timer);
  }, [autoRefresh, loadData]);

  const handleUserFilterChange = (nextUserId: string) => {
    setSelectedUserId(nextUserId);
    if (nextUserId) {
      setSearchParams({ user_id: nextUserId });
    } else {
      setSearchParams({});
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-col justify-between gap-4 border-b border-white/10 pb-6 sm:flex-row sm:items-end">
        <div>
          <Badge variant="accent" className="mb-4">
            PLATFORM ADMIN // LIVE USER ACTIVITY MONITOR
          </Badge>
          <h1 className="text-2xl font-light tracking-tight text-white sm:text-3xl">
            User Activity &amp; Audit Feed
          </h1>
          <p className="mt-2 text-sm font-light text-[#71717A]">
            Monitor real-time actions performed by registered users across
            logins, emails, AI drafting, documents, and connected accounts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <label className="flex cursor-pointer items-center gap-2 border border-white/10 bg-[#0F0F11] px-3 py-2 text-xs text-[#A1A1AA]">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
              className="h-3.5 w-3.5 accent-[#6366F1]"
            />
            Auto-refresh (15s)
          </label>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadData()}
            disabled={isLoading}
            className="gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </div>

      {/* Filters */}
      <div className="grid grid-cols-1 gap-4 border border-white/10 bg-[#0F0F11] p-3 sm:grid-cols-3 sm:p-4">
        <div>
          <label
            htmlFor="admin-activity-user-filter"
            className="block font-mono-light text-[11px] uppercase tracking-[0.12em] text-[#71717A]"
          >
            Filter by User
          </label>
          <select
            id="admin-activity-user-filter"
            value={selectedUserId}
            onChange={(e) => handleUserFilterChange(e.target.value)}
            className="mt-1.5 h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-sm text-white focus:border-[#6366F1] focus:outline-none"
          >
            <option value="">All Users</option>
            {users.map((u) => (
              <option key={u.id} value={u.id}>
                {u.full_name} ({u.email})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="admin-activity-type-filter"
            className="block font-mono-light text-[11px] uppercase tracking-[0.12em] text-[#71717A]"
          >
            Filter by Action
          </label>
          <select
            id="admin-activity-type-filter"
            value={selectedType}
            onChange={(e) => setSelectedType(e.target.value)}
            className="mt-1.5 h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-sm text-white focus:border-[#6366F1] focus:outline-none"
          >
            {ACTIVITY_TYPE_FILTERS.map((opt) => (
              <option key={opt.value || "all"} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-end justify-between border border-white/10 bg-[#0A0A0A] px-4 py-2.5">
          <div>
            <p className="font-mono-light text-[11px] uppercase tracking-[0.12em] text-[#71717A]">
              Matching Events
            </p>
            <p className="mt-0.5 text-lg font-semibold text-white">{total}</p>
          </div>
          <Activity className="h-5 w-5 text-[#6366F1]" />
        </div>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {selectedUserId && (
        <Alert variant="info">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>
              Showing activity strictly for{" "}
              <strong>
                {users.find((u) => u.id === selectedUserId)?.email ??
                  selectedUserId}
              </strong>
              .
            </span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => handleUserFilterChange("")}
            >
              Show All Users
            </Button>
          </div>
        </Alert>
      )}

      {isLoading && items.length === 0 ? (
        <div className="border border-white/10 bg-[#0F0F11] p-6 font-mono-light text-xs uppercase tracking-[0.14em] text-[#71717A]">
          Loading User Activity Feed...
        </div>
      ) : items.length === 0 ? (
        <div className="border border-white/10 bg-[#0F0F11] p-8 text-center text-sm font-light text-[#71717A]">
          No user activity recorded yet for the selected filters.
        </div>
      ) : (
        <div className="overflow-x-auto border border-white/10 bg-[#0F0F11]">
          <table className="w-full min-w-[780px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-white/10 bg-[#0A0A0A] font-mono-light text-[11px] uppercase tracking-[0.14em] text-[#71717A]">
                <th className="px-5 py-3.5 font-normal">Time</th>
                <th className="px-5 py-3.5 font-normal">User</th>
                <th className="px-5 py-3.5 font-normal">Action</th>
                <th className="px-5 py-3.5 font-normal">Activity Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06] font-light">
              {items.map((item) => {
                const badge = formatActivityBadge(item.activity_type);
                return (
                  <tr key={item.id} className="hover:bg-white/[0.02]">
                    <td className="whitespace-nowrap px-5 py-4 font-mono-light text-xs text-[#71717A]">
                      {new Date(item.created_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-4">
                      <p className="text-white">{item.user_full_name}</p>
                      <p className="font-mono-light text-xs text-[#71717A]">
                        {item.user_email}
                      </p>
                    </td>
                    <td className="px-5 py-4">
                      <Badge variant={badge.variant}>{badge.label}</Badge>
                    </td>
                    <td className="px-5 py-4 text-[#D4D4D8]">
                      {item.description}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
