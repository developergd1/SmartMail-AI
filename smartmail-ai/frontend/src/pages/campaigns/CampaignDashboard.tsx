import { useEffect, useState } from "react";
import { Plus, RefreshCw, Search, ShieldOff, Trash2 } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { CampaignTable } from "@/components/campaigns/CampaignTable";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useCampaigns } from "@/hooks/useCampaigns";
import {
  addWorkspaceSuppression,
  deleteCampaignDraft,
  deleteWorkspaceSuppression,
  duplicateCampaign,
  listWorkspaceSuppressions,
} from "@/services/campaign.service";
import type { SuppressionEntryItem } from "@/types/campaign.types";

export function CampaignDashboard() {
  const navigate = useNavigate();
  const {
    campaigns,
    stats,
    page,
    totalPages,
    filters,
    isLoading,
    error,
    updateFilters,
    refresh,
  } = useCampaigns();

  const [actionError, setActionError] = useState<string | null>(null);
  const [showSuppressions, setShowSuppressions] = useState(false);
  const [suppressions, setSuppressions] = useState<SuppressionEntryItem[]>([]);
  const [newSuppressEmail, setNewSuppressEmail] = useState("");

  useEffect(() => {
    if (!showSuppressions) return;
    void listWorkspaceSuppressions()
      .then((res) => setSuppressions(res.data))
      .catch(() => {});
  }, [showSuppressions]);

  const handleDuplicate = async (campaignId: string) => {
    setActionError(null);
    try {
      const res = await duplicateCampaign(campaignId);
      navigate(`/campaigns/${res.data.id}/edit`);
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to duplicate campaign."
      );
    }
  };

  const handleDeleteDraft = async (campaignId: string) => {
    setActionError(null);
    try {
      await deleteCampaignDraft(campaignId);
      await refresh();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to delete campaign draft."
      );
    }
  };

  const handleAddSuppression = async () => {
    if (!newSuppressEmail.trim()) return;
    setActionError(null);
    try {
      const created = await addWorkspaceSuppression(newSuppressEmail.trim());
      setSuppressions((prev) => [created, ...prev.filter((i) => i.id !== created.id)]);
      setNewSuppressEmail("");
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to suppress email."
      );
    }
  };

  const handleRemoveSuppression = async (id: string) => {
    try {
      await deleteWorkspaceSuppression(id);
      setSuppressions((prev) => prev.filter((item) => item.id !== id));
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to remove suppression."
      );
    }
  };

  const statCards = [
    { label: "Total Campaigns", value: stats.total_campaigns, cls: "text-white" },
    { label: "Drafts", value: stats.draft_campaigns, cls: "text-zinc-300" },
    { label: "Active", value: stats.active_campaigns, cls: "text-indigo-400" },
    { label: "Completed", value: stats.completed_campaigns, cls: "text-emerald-400" },
    { label: "Failed / Cancelled", value: stats.failed_campaigns, cls: "text-rose-400" },
    { label: "Total Recipients", value: stats.total_recipients, cls: "text-white" },
    { label: "Total Sent", value: stats.total_sent, cls: "text-emerald-400" },
    { label: "Total Failed", value: stats.total_failed, cls: "text-rose-400" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border border-white/10 bg-[#0F0F11] p-6 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-medium tracking-tight text-white">
            Bulk Email Campaigns
          </h1>
          <p className="mt-1 text-sm font-normal text-[#A1A1AA]">
            Import recipients, personalize templates, and send bulk outreach.
          </p>
        </div>
        <div className="flex flex-wrap gap-2 shrink-0">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setShowSuppressions((s) => !s)}
          >
            <ShieldOff className="h-3.5 w-3.5" />
            Suppression List
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void refresh()}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
          <Button asChild size="sm">
            <Link to="/campaigns/new">
              <Plus className="h-3.5 w-3.5" />
              Create Campaign
            </Link>
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        {statCards.map((c) => (
          <div
            key={c.label}
            className="border border-white/10 bg-[#0F0F11] px-4 py-4"
          >
            <p className="text-xs font-medium text-[#A1A1AA]">
              {c.label}
            </p>
            <p className={`mt-1.5 text-2xl font-medium ${c.cls}`}>
              {c.value.toLocaleString()}
            </p>
          </div>
        ))}
      </div>

      {(error || actionError) && (
        <Alert variant="error" className="text-xs">
          {actionError || error}
        </Alert>
      )}

      {showSuppressions && (
        <div className="border border-white/10 bg-[#0F0F11] p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-normal text-white">
                Workspace Suppression & Unsubscribe List
              </h2>
              <p className="text-xs font-light text-[#A1A1AA]">
                Addresses here are automatically excluded from all current and future bulk campaigns.
              </p>
            </div>
          </div>
          <div className="flex gap-2">
            <Input
              placeholder="Suppress email address..."
              value={newSuppressEmail}
              onChange={(e) => setNewSuppressEmail(e.target.value)}
            />
            <Button
              type="button"
              size="sm"
              onClick={() => void handleAddSuppression()}
            >
              Add Suppression
            </Button>
          </div>
          {suppressions.length === 0 ? (
            <p className="text-xs font-light text-[#71717A]">
              No suppressed email addresses in this workspace yet.
            </p>
          ) : (
            <div className="divide-y divide-white/[0.06] border border-white/10 bg-[#0A0A0A]">
              {suppressions.map((entry) => (
                <div
                  key={entry.id}
                  className="flex items-center justify-between px-4 py-2.5 text-xs"
                >
                  <div>
                    <span className="text-white">{entry.email}</span>
                    <span className="ml-2 text-[#71717A]">
                      ({entry.reason} • {entry.source})
                    </span>
                  </div>
                  <button
                    type="button"
                    aria-label={`Remove suppression ${entry.email}`}
                    onClick={() => void handleRemoveSuppression(entry.id)}
                    className="text-[#71717A] hover:text-rose-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 border border-white/10 bg-[#0F0F11] p-4">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#71717A]" />
          <Input
            placeholder="Search campaigns by name or subject..."
            value={filters.search ?? ""}
            onChange={(e) => updateFilters({ search: e.target.value })}
            className="pl-9"
          />
        </div>
        <select
          aria-label="Filter campaigns by status"
          value={filters.status ?? "all"}
          onChange={(e) => updateFilters({ status: e.target.value })}
          className="h-10 border border-white/10 bg-[#0A0A0A] px-3 text-xs font-light text-white"
        >
          <option value="all">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="validated">Validated</option>
          <option value="queued">Queued</option>
          <option value="sending">Sending</option>
          <option value="paused">Paused</option>
          <option value="completed">Completed</option>
          <option value="completed_with_errors">Completed with Errors</option>
          <option value="failed">Failed</option>
          <option value="cancelled">Cancelled</option>
        </select>
        <select
          aria-label="Sort campaigns"
          value={`${filters.sortBy ?? "created_at"}:${filters.sortOrder ?? "desc"}`}
          onChange={(e) => {
            const [sb, so] = e.target.value.split(":");
            updateFilters({
              sortBy: sb as typeof filters.sortBy,
              sortOrder: so as "asc" | "desc",
            });
          }}
          className="h-10 border border-white/10 bg-[#0A0A0A] px-3 text-xs font-light text-white"
        >
          <option value="created_at:desc">Newest First</option>
          <option value="created_at:asc">Oldest First</option>
          <option value="campaign_name:asc">Name (A–Z)</option>
          <option value="total_recipients:desc">Most Recipients</option>
        </select>
      </div>

      {isLoading ? (
        <div className="h-40 animate-pulse border border-white/10 bg-[#0F0F11]" />
      ) : (
        <CampaignTable
          campaigns={campaigns}
          onDuplicate={(id) => void handleDuplicate(id)}
          onDeleteDraft={(id) => void handleDeleteDraft(id)}
        />
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => updateFilters({ page: Math.max(1, page - 1) })}
            >
              Previous
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={page >= totalPages}
              onClick={() => updateFilters({ page: page + 1 })}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
