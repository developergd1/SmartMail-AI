import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Activity, CheckCircle2, Clock, ShieldCheck, XCircle } from "lucide-react";
import { Link } from "react-router-dom";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  getPlatformUser,
  getPlatformUserActivity,
  listPlatformUsers,
  updatePlatformUserApproval,
  updatePlatformUserStatus,
} from "@/services/admin.service";
import type {
  AccountStatus,
  AdminUserActivitySummaryResponse,
  AdminUserRecord,
  ApprovalStatus,
} from "@/types/auth";

type AdminFilterTab = "pending" | "approved" | "rejected" | "suspended" | "all";

export function AdminUsersPage() {
  const [users, setUsers] = useState<AdminUserRecord[]>([]);
  const [selectedUser, setSelectedUser] = useState<AdminUserRecord | null>(
    null
  );
  const [selectedActivity, setSelectedActivity] =
    useState<AdminUserActivitySummaryResponse | null>(null);
  const [activityLoading, setActivityLoading] = useState(false);
  const [activityCategory, setActivityCategory] = useState<string>("all");
  const activityPanelRef = useRef<HTMLDivElement | null>(null);
  const [activeTab, setActiveTab] = useState<AdminFilterTab>("pending");
  const [isLoading, setIsLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadUsers = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const list = await listPlatformUsers();
      const managedUsers = list.filter((u) => u.account_type !== "super_admin");
      setUsers(managedUsers);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load user requests."
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const counts = useMemo(() => {
    let pending = 0;
    let approved = 0;
    let rejected = 0;
    let suspended = 0;
    for (const u of users) {
      if (u.status === "suspended") {
        suspended += 1;
      }
      if (u.approval_status === "pending") {
        pending += 1;
      } else if (u.approval_status === "approved") {
        approved += 1;
      } else if (u.approval_status === "rejected") {
        rejected += 1;
      }
    }
    return { pending, approved, rejected, suspended, all: users.length };
  }, [users]);

  // If there are no pending approvals on initial load, default smoothly to All Users.
  useEffect(() => {
    if (!isLoading && counts.pending === 0 && activeTab === "pending" && users.length > 0) {
      setActiveTab("all");
    }
  }, [activeTab, counts.pending, isLoading, users.length]);

  const filteredUsers = useMemo(() => {
    switch (activeTab) {
      case "pending":
        return users.filter((u) => u.approval_status === "pending");
      case "approved":
        return users.filter((u) => u.approval_status === "approved");
      case "rejected":
        return users.filter((u) => u.approval_status === "rejected");
      case "suspended":
        return users.filter((u) => u.status === "suspended");
      case "all":
      default:
        return users;
    }
  }, [activeTab, users]);

  const handleInspect = async (userId: string) => {
    setError(null);
    setActivityLoading(true);
    setActivityCategory("all");
    try {
      const [detail, activitySummary] = await Promise.all([
        getPlatformUser(userId),
        getPlatformUserActivity(userId, { limit: 50 }),
      ]);
      setSelectedUser(detail);
      setSelectedActivity(activitySummary);
      window.setTimeout(() => {
        activityPanelRef.current?.scrollIntoView?.({
          behavior: "smooth",
          block: "nearest",
        });
      }, 40);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load user activity."
      );
    } finally {
      setActivityLoading(false);
    }
  };

  const filteredSelectedActivityItems = useMemo(() => {
    if (!selectedActivity) return [];
    if (activityCategory === "all") return selectedActivity.items;
    return selectedActivity.items.filter((act) => {
      switch (activityCategory) {
        case "auth":
          return (
            act.activity_type.startsWith("user_") ||
            act.activity_type === "approval_requested" ||
            act.activity_type === "password_changed"
          );
        case "email":
          return (
            act.activity_type.startsWith("email_") &&
            !act.activity_type.startsWith("email_account_")
          ) || act.activity_type.startsWith("draft_") || act.activity_type.startsWith("campaign.");
        case "ai":
          return act.activity_type.startsWith("ai_");
        case "documents":
          return act.activity_type.startsWith("document_");
        case "accounts":
          return act.activity_type.startsWith("email_account_");
        default:
          return true;
      }
    });
  }, [activityCategory, selectedActivity]);

  const handleApprovalChange = async (
    target: AdminUserRecord,
    nextApproval: ApprovalStatus
  ) => {
    setError(null);
    setNotice(null);
    setBusyId(target.id);
    try {
      const updated = await updatePlatformUserApproval(target.id, nextApproval);
      setUsers((prev) => prev.map((u) => (u.id === target.id ? updated : u)));
      if (selectedUser?.id === target.id) {
        setSelectedUser(updated);
      }
      setNotice(
        nextApproval === "approved"
          ? `Approved ${updated.email}. User can now access SmartMail AI features.`
          : nextApproval === "rejected"
            ? `Declined access request for ${updated.email}.`
            : `Reset approval status for ${updated.email} to pending.`
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to update approval status."
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleStatusToggle = async (
    target: AdminUserRecord,
    nextStatus: AccountStatus
  ) => {
    setError(null);
    setNotice(null);
    setBusyId(target.id);
    try {
      const updated = await updatePlatformUserStatus(target.id, nextStatus);
      setUsers((prev) => prev.map((u) => (u.id === target.id ? updated : u)));
      if (selectedUser?.id === target.id) {
        setSelectedUser(updated);
      }
      setNotice(
        `${updated.email} is now ${updated.status === "active" ? "active" : "suspended"}.`
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to update account status."
      );
    } finally {
      setBusyId(null);
    }
  };

  const tabs: Array<{ id: AdminFilterTab; label: string; count: number }> = [
    { id: "pending", label: "Pending Approvals", count: counts.pending },
    { id: "approved", label: "Approved", count: counts.approved },
    { id: "rejected", label: "Rejected", count: counts.rejected },
    { id: "suspended", label: "Suspended", count: counts.suspended },
    { id: "all", label: "All Accounts", count: counts.all },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-white/10 pb-6 sm:flex-row sm:items-end">
        <div>
          <Badge variant="accent" className="mb-4">
            PLATFORM ADMIN // ACCESS &amp; APPROVAL CONTROL
          </Badge>
          <h1 className="text-2xl font-light tracking-tight text-white sm:text-3xl">
            User Approvals &amp; Account Administration
          </h1>
          <p className="mt-2 text-sm font-light text-[#71717A]">
            Review login approval requests and manage platform access for
            registered user accounts.
          </p>
        </div>

        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void loadUsers()}
          disabled={isLoading}
        >
          Refresh Queue
        </Button>
      </div>

      {/* Admin Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <button
          type="button"
          onClick={() => setActiveTab("pending")}
          className={`flex flex-col justify-between border bg-[#0F0F11] p-5 text-left transition-colors ${
            activeTab === "pending"
              ? "border-[#6366F1]/60"
              : "border-white/10 hover:border-white/25"
          }`}
        >
          <div className="flex w-full items-center justify-between text-xs uppercase tracking-wider text-[#A1A1AA]">
            <span>Pending Approvals</span>
            <Clock className="h-4 w-4 shrink-0 text-[#6366F1]" />
          </div>
          <p className="mt-3 text-2xl font-semibold text-white">
            {counts.pending}
          </p>
          <p className="mt-1 text-xs text-[#71717A]">
            Awaiting admin review
          </p>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("approved")}
          className={`flex flex-col justify-between border bg-[#0F0F11] p-5 text-left transition-colors ${
            activeTab === "approved"
              ? "border-[#6366F1]/60"
              : "border-white/10 hover:border-white/25"
          }`}
        >
          <div className="flex w-full items-center justify-between text-xs uppercase tracking-wider text-[#A1A1AA]">
            <span>Approved Users</span>
            <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400" />
          </div>
          <p className="mt-3 text-2xl font-semibold text-white">
            {counts.approved}
          </p>
          <p className="mt-1 text-xs text-[#71717A]">
            Authorized for feature access
          </p>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("rejected")}
          className={`flex flex-col justify-between border bg-[#0F0F11] p-5 text-left transition-colors ${
            activeTab === "rejected"
              ? "border-[#6366F1]/60"
              : "border-white/10 hover:border-white/25"
          }`}
        >
          <div className="flex w-full items-center justify-between text-xs uppercase tracking-wider text-[#A1A1AA]">
            <span>Rejected Requests</span>
            <XCircle className="h-4 w-4 shrink-0 text-rose-400" />
          </div>
          <p className="mt-3 text-2xl font-semibold text-white">
            {counts.rejected}
          </p>
          <p className="mt-1 text-xs text-[#71717A]">
            Blocked from features
          </p>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("suspended")}
          className={`flex flex-col justify-between border bg-[#0F0F11] p-5 text-left transition-colors ${
            activeTab === "suspended"
              ? "border-[#6366F1]/60"
              : "border-white/10 hover:border-white/25"
          }`}
        >
          <div className="flex w-full items-center justify-between text-xs uppercase tracking-wider text-[#A1A1AA]">
            <span>Suspended Accounts</span>
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#71717A]" />
          </div>
          <p className="mt-3 text-2xl font-semibold text-white">
            {counts.suspended}
          </p>
          <p className="mt-1 text-xs text-[#71717A]">
            Disabled by admin
          </p>
        </button>
      </div>

      {counts.pending > 0 && activeTab !== "pending" && (
        <Alert variant="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>
              {counts.pending}{" "}
              {counts.pending === 1 ? "user is" : "users are"} waiting for admin
              approval to access platform features.
            </span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setActiveTab("pending")}
            >
              Review Pending Approvals
            </Button>
          </div>
        </Alert>
      )}

      {error && <Alert variant="error">{error}</Alert>}
      {notice && <Alert variant="success">{notice}</Alert>}

      {/* Filter Tabs */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
        {tabs.map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center justify-between gap-2 border px-3.5 py-2.5 text-xs font-medium transition-colors ${
                isActive
                  ? "border-[#6366F1] bg-[#18181B] text-white"
                  : "border-white/10 bg-[#0F0F11] text-[#A1A1AA] hover:border-white/25 hover:text-white"
              }`}
            >
              <span className="truncate">{tab.label}</span>
              <span className="shrink-0 border border-white/10 bg-[#0A0A0A] px-1.5 py-0.5 font-mono-light text-[10px] text-[#D4D4D8]">
                {tab.count}
              </span>
            </button>
          );
        })}
      </div>

      {isLoading ? (
        <div className="border border-white/10 bg-[#0F0F11] p-6 font-mono-light text-xs uppercase tracking-[0.14em] text-[#71717A]">
          Loading Admin Queue...
        </div>
      ) : filteredUsers.length === 0 ? (
        <div className="border border-white/10 bg-[#0F0F11] p-8 text-center text-sm font-light text-[#71717A]">
          No accounts match this filter.
        </div>
      ) : (
        <div className="overflow-x-auto border border-white/10 bg-[#0F0F11]">
          <table className="w-full min-w-[920px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-white/10 bg-[#0A0A0A] font-mono-light text-[11px] uppercase tracking-[0.14em] text-[#71717A]">
                <th className="whitespace-nowrap px-4 py-3.5 font-normal">User</th>
                <th className="whitespace-nowrap px-4 py-3.5 font-normal">Email</th>
                <th className="whitespace-nowrap px-4 py-3.5 font-normal">Company</th>
                <th className="whitespace-nowrap px-4 py-3.5 font-normal">Approval</th>
                <th className="whitespace-nowrap px-4 py-3.5 font-normal">Status</th>
                <th className="whitespace-nowrap px-4 py-3.5 font-normal">Requested</th>
                <th className="whitespace-nowrap px-4 py-3.5 text-right font-normal">
                  Admin Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06] font-light">
              {filteredUsers.map((item) => {
                const isBusy = busyId === item.id;
                const isSelected = selectedUser?.id === item.id;
                const approvalBadgeVariant =
                  item.approval_status === "approved"
                    ? "ok"
                    : item.approval_status === "rejected"
                      ? "error"
                      : "accent";
                return (
                  <tr
                    key={item.id}
                    onClick={() => void handleInspect(item.id)}
                    title={`Click to view activity for ${item.email}`}
                    className={`group cursor-pointer transition-colors ${
                      isSelected
                        ? "bg-[#6366F1]/10"
                        : "hover:bg-white/[0.03]"
                    }`}
                  >
                    <td className="whitespace-nowrap px-4 py-4 font-normal text-white">
                      {item.full_name}
                    </td>
                    <td className="whitespace-nowrap px-4 py-4 text-[#A1A1AA] underline-offset-4 group-hover:text-white group-hover:underline">
                      {item.email}
                    </td>
                    <td className="whitespace-nowrap px-4 py-4 text-[#71717A]">
                      {item.company_name || "—"}
                    </td>
                    <td className="whitespace-nowrap px-4 py-4">
                      <Badge variant={approvalBadgeVariant}>
                        {item.approval_status}
                      </Badge>
                    </td>
                    <td className="whitespace-nowrap px-4 py-4">
                      <Badge
                        variant={item.status === "active" ? "ok" : "error"}
                      >
                        {item.status}
                      </Badge>
                    </td>
                    <td className="whitespace-nowrap px-4 py-4 font-mono-light text-xs text-[#71717A]">
                      {new Date(
                        item.approval_requested_at || item.created_at
                      ).toLocaleDateString()}
                    </td>
                    <td
                      className="whitespace-nowrap px-4 py-4 text-right"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="inline-flex flex-nowrap items-center justify-end gap-2">
                        {item.approval_status !== "approved" && (
                          <Button
                            type="button"
                            variant="primary"
                            size="sm"
                            disabled={isBusy}
                            onClick={() =>
                              void handleApprovalChange(item, "approved")
                            }
                            className="h-8 px-2.5 text-xs"
                          >
                            Approve
                          </Button>
                        )}
                        {item.approval_status !== "rejected" && (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            disabled={isBusy}
                            onClick={() =>
                              void handleApprovalChange(item, "rejected")
                            }
                            className="h-8 border-rose-500/40 px-2.5 text-xs text-rose-300 hover:bg-rose-500/10"
                          >
                            {item.approval_status === "approved"
                              ? "Revoke"
                              : "Reject"}
                          </Button>
                        )}
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={isBusy}
                          onClick={() =>
                            void handleStatusToggle(
                              item,
                              item.status === "active" ? "suspended" : "active"
                            )
                          }
                          className="h-8 px-2.5 text-xs"
                        >
                          {item.status === "active" ? "Suspend" : "Activate"}
                        </Button>
                        <Button
                          type="button"
                          variant={isSelected ? "primary" : "outline"}
                          size="sm"
                          onClick={() => void handleInspect(item.id)}
                          className="h-8 gap-1.5 px-2.5 text-xs"
                        >
                          <Activity className="h-3.5 w-3.5" />
                          Activity
                        </Button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {selectedUser && (
        <div
          ref={activityPanelRef}
          className="space-y-6 border border-[#6366F1]/40 bg-[#0F0F11] p-6"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] pb-4">
            <div>
              <p className="font-mono-light text-[11px] uppercase tracking-[0.16em] text-[#6366F1]">
                User-Specific Activity &amp; Audit (Only Selected User)
              </p>
              <h2 className="mt-1 text-lg font-normal text-white">
                {selectedUser.full_name}{" "}
                <span className="font-mono-light text-sm text-[#A1A1AA]">
                  ({selectedUser.email})
                </span>
              </h2>
            </div>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void handleInspect(selectedUser.id)}
                disabled={activityLoading}
              >
                {activityLoading ? "Refreshing..." : "Refresh Activity"}
              </Button>
              <Button asChild variant="outline" size="sm">
                <Link
                  to={`/admin/activity?user_id=${encodeURIComponent(selectedUser.id)}`}
                >
                  Open Full Feed
                </Link>
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => {
                  setSelectedUser(null);
                  setSelectedActivity(null);
                }}
              >
                Close
              </Button>
            </div>
          </div>

          <dl className="grid grid-cols-1 gap-4 text-xs font-light sm:grid-cols-3">
            <div>
              <dt className="text-[#71717A]">Account ID</dt>
              <dd className="mt-1 font-mono-light text-white">
                {selectedUser.id}
              </dd>
            </div>
            <div>
              <dt className="text-[#71717A]">Email</dt>
              <dd className="mt-1 text-white">{selectedUser.email}</dd>
            </div>
            <div>
              <dt className="text-[#71717A]">Approval Status</dt>
              <dd className="mt-1 text-white uppercase">
                {selectedUser.approval_status}
              </dd>
            </div>
            <div>
              <dt className="text-[#71717A]">Approval Requested</dt>
              <dd className="mt-1 font-mono-light text-white">
                {selectedUser.approval_requested_at
                  ? new Date(selectedUser.approval_requested_at).toLocaleString()
                  : "—"}
              </dd>
            </div>
            <div>
              <dt className="text-[#71717A]">Approved At</dt>
              <dd className="mt-1 font-mono-light text-white">
                {selectedUser.approved_at
                  ? new Date(selectedUser.approved_at).toLocaleString()
                  : "Not approved yet"}
              </dd>
            </div>
            <div>
              <dt className="text-[#71717A]">Last Login</dt>
              <dd className="mt-1 font-mono-light text-white">
                {selectedUser.last_login_at
                  ? new Date(selectedUser.last_login_at).toLocaleString()
                  : "Never"}
              </dd>
            </div>
          </dl>

          {selectedActivity && (
            <>
              <div className="grid grid-cols-2 gap-3 border-t border-white/[0.06] pt-4 sm:grid-cols-5">
                <div className="border border-white/10 bg-[#0A0A0A] p-3">
                  <p className="text-[11px] uppercase tracking-wider text-[#71717A]">
                    Emails Sent
                  </p>
                  <p className="mt-1 text-lg font-semibold text-white">
                    {selectedActivity.stats.emails_sent_count}
                  </p>
                </div>
                <div className="border border-white/10 bg-[#0A0A0A] p-3">
                  <p className="text-[11px] uppercase tracking-wider text-[#71717A]">
                    Drafts
                  </p>
                  <p className="mt-1 text-lg font-semibold text-white">
                    {selectedActivity.stats.drafts_count}
                  </p>
                </div>
                <div className="border border-white/10 bg-[#0A0A0A] p-3">
                  <p className="text-[11px] uppercase tracking-wider text-[#71717A]">
                    Documents
                  </p>
                  <p className="mt-1 text-lg font-semibold text-white">
                    {selectedActivity.stats.documents_count}
                  </p>
                </div>
                <div className="border border-white/10 bg-[#0A0A0A] p-3">
                  <p className="text-[11px] uppercase tracking-wider text-[#71717A]">
                    Mail Accounts
                  </p>
                  <p className="mt-1 text-lg font-semibold text-white">
                    {selectedActivity.stats.connected_accounts_count}
                  </p>
                </div>
                <div className="border border-white/10 bg-[#0A0A0A] p-3">
                  <p className="text-[11px] uppercase tracking-wider text-[#71717A]">
                    AI Drafts
                  </p>
                  <p className="mt-1 text-lg font-semibold text-white">
                    {selectedActivity.stats.ai_conversations_count}
                  </p>
                </div>
              </div>

              <div className="border-t border-white/[0.06] pt-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                  <h3 className="text-xs font-medium uppercase tracking-wider text-[#A1A1AA]">
                    Activity Timeline for {selectedUser.email} (
                    {filteredSelectedActivityItems.length})
                  </h3>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      { id: "all", label: "All" },
                      { id: "auth", label: "Logins & Auth" },
                      { id: "email", label: "Emails" },
                      { id: "ai", label: "AI Assistant" },
                      { id: "documents", label: "Documents" },
                      { id: "accounts", label: "Mail Accounts" },
                    ].map((cat) => (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => setActivityCategory(cat.id)}
                        className={`border px-2.5 py-1 text-[11px] transition-colors ${
                          activityCategory === cat.id
                            ? "border-[#6366F1] bg-[#18181B] text-white"
                            : "border-white/10 bg-[#0A0A0A] text-[#A1A1AA] hover:text-white"
                        }`}
                      >
                        {cat.label}
                      </button>
                    ))}
                  </div>
                </div>
                {filteredSelectedActivityItems.length === 0 ? (
                  <p className="text-xs font-light text-[#71717A]">
                    No activity recorded for this user in this category yet.
                  </p>
                ) : (
                  <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                    {filteredSelectedActivityItems.map((act) => (
                      <div
                        key={act.id}
                        className="flex flex-col justify-between gap-2 border border-white/[0.06] bg-[#0A0A0A] px-4 py-3 text-xs sm:flex-row sm:items-center"
                      >
                        <div className="flex flex-wrap items-center gap-2.5">
                          <Badge variant="neutral">
                            {act.activity_type.replace(/_/g, " ")}
                          </Badge>
                          <span className="text-[#D4D4D8]">
                            {act.description}
                          </span>
                        </div>
                        <span className="shrink-0 font-mono-light text-[11px] text-[#71717A]">
                          {new Date(act.created_at).toLocaleString()}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
