import { useCallback, useEffect, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  getPlatformUser,
  listPlatformUsers,
  updatePlatformUserStatus,
} from "@/services/admin.service";
import type { AccountStatus, AdminUserRecord } from "@/types/auth";

export function AdminUsersPage() {
  const [users, setUsers] = useState<AdminUserRecord[]>([]);
  const [selectedUser, setSelectedUser] = useState<AdminUserRecord | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadUsers = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const list = await listPlatformUsers();
      setUsers(list);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load registered users."
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleInspect = async (userId: string) => {
    setError(null);
    try {
      const detail = await getPlatformUser(userId);
      setSelectedUser(detail);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load user details."
      );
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
        `${updated.email} is now ${updated.status === "active" ? "active" : "deactivated"}.`
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to update account status."
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-col justify-between gap-4 border-b border-white/10 pb-6 sm:flex-row sm:items-end">
        <div>
          <Badge variant="accent" className="mb-4">
            PLATFORM ADMIN // REGISTERED ACCOUNTS
          </Badge>
          <h1 className="text-2xl font-light tracking-tight text-white sm:text-3xl">
            Registered Users Management
          </h1>
          <p className="mt-2 text-sm font-light text-[#71717A]">
            Monitor registered accounts and activate or deactivate platform
            access.
          </p>
        </div>

        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void loadUsers()}
          disabled={isLoading}
        >
          Refresh List
        </Button>
      </div>

      {error && <Alert variant="error">{error}</Alert>}
      {notice && <Alert variant="success">{notice}</Alert>}

      {isLoading ? (
        <div className="border border-white/10 bg-[#0F0F11] p-6 font-mono-light text-xs uppercase tracking-[0.14em] text-[#71717A]">
          Loading Platform Users...
        </div>
      ) : (
        <div className="overflow-x-auto border border-white/10 bg-[#0F0F11]">
          <table className="w-full min-w-[740px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-white/10 bg-[#0A0A0A] font-mono-light text-[11px] uppercase tracking-[0.14em] text-[#71717A]">
                <th className="px-5 py-3.5 font-normal">Name</th>
                <th className="px-5 py-3.5 font-normal">Email</th>
                <th className="px-5 py-3.5 font-normal">Type</th>
                <th className="px-5 py-3.5 font-normal">Company</th>
                <th className="px-5 py-3.5 font-normal">Status</th>
                <th className="px-5 py-3.5 font-normal">Created</th>
                <th className="px-5 py-3.5 font-normal text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06] font-light">
              {users.map((item) => {
                const isSuper = item.account_type === "super_admin";
                const isBusy = busyId === item.id;
                return (
                  <tr key={item.id} className="hover:bg-white/[0.02]">
                    <td className="px-5 py-4 text-white">{item.full_name}</td>
                    <td className="px-5 py-4 text-[#71717A]">{item.email}</td>
                    <td className="px-5 py-4">
                      <Badge variant={isSuper ? "accent" : "neutral"}>
                        {item.account_type}
                      </Badge>
                    </td>
                    <td className="px-5 py-4 text-[#71717A]">
                      {item.company_name || "—"}
                    </td>
                    <td className="px-5 py-4">
                      <Badge variant={item.status === "active" ? "ok" : "error"}>
                        {item.status}
                      </Badge>
                    </td>
                    <td className="px-5 py-4 font-mono-light text-xs text-[#71717A]">
                      {new Date(item.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-5 py-4 text-right">
                      <div className="inline-flex items-center gap-2">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => void handleInspect(item.id)}
                          className="h-8 px-2.5 text-xs"
                        >
                          Details
                        </Button>
                        {!isSuper && (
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
                            className="h-8 px-3 text-xs"
                          >
                            {item.status === "active" ? "Deactivate" : "Activate"}
                          </Button>
                        )}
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
        <div className="border border-white/10 bg-[#0F0F11] p-6">
          <div className="flex items-center justify-between border-b border-white/[0.06] pb-4">
            <div>
              <p className="font-mono-light text-[11px] uppercase tracking-[0.16em] text-[#6366F1]">
                Platform Account Record
              </p>
              <h2 className="mt-1 text-lg font-normal text-white">
                {selectedUser.full_name}
              </h2>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setSelectedUser(null)}
            >
              Close
            </Button>
          </div>
          <dl className="mt-4 grid grid-cols-1 gap-4 text-xs font-light sm:grid-cols-3">
            <div>
              <dt className="text-[#71717A]">Email</dt>
              <dd className="mt-1 text-white">{selectedUser.email}</dd>
            </div>
            <div>
              <dt className="text-[#71717A]">Workspace ID</dt>
              <dd className="mt-1 font-mono-light text-white">
                {selectedUser.workspace_id}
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
        </div>
      )}
    </div>
  );
}
