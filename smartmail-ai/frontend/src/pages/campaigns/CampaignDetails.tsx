import { useCallback, useEffect, useState } from "react";
import {
  ArrowLeft,
  Download,
  Edit,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  XCircle,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { CampaignProgress } from "@/components/campaigns/CampaignProgress";
import { PersonalizationPreview } from "@/components/campaigns/PersonalizationPreview";
import { RecipientDeliveryTable } from "@/components/campaigns/RecipientDeliveryTable";
import { campaignStatusBadge } from "@/components/campaigns/CampaignTable";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  cancelCampaign,
  downloadCampaignCsv,
  getCampaignAnalytics,
  listCampaignRecipients,
  pauseCampaign,
  resumeCampaign,
  retryFailedCampaignRecipients,
  retrySingleCampaignRecipient,
} from "@/services/campaign.service";
import type {
  CampaignAnalyticsData,
  CampaignRecipientPage,
} from "@/types/campaign.types";

export function CampaignDetails() {
  const { campaignId } = useParams<{ campaignId: string }>();
  const [analytics, setAnalytics] = useState<CampaignAnalyticsData | null>(null);
  const [recipients, setRecipients] = useState<CampaignRecipientPage | null>(null);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [isLoading, setIsLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!campaignId) return;
    setIsLoading(true);
    setError(null);
    try {
      const [anaRes, recRes] = await Promise.all([
        getCampaignAnalytics(campaignId),
        listCampaignRecipients(campaignId, {
          page,
          limit: 20,
          search,
          status: statusFilter,
        }),
      ]);
      setAnalytics(anaRes.data);
      setRecipients(recRes.data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load campaign details."
      );
    } finally {
      setIsLoading(false);
    }
  }, [campaignId, page, search, statusFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    const status = analytics?.campaign.status;
    if (status !== "queued" && status !== "sending" && status !== "scheduled") {
      return;
    }
    const timer = window.setInterval(() => {
      void loadAll();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [analytics?.campaign.status, loadAll]);

  const runAction = async (
    fn: (id: string) => Promise<{ message: string }>
  ) => {
    if (!campaignId) return;
    setActionBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await fn(campaignId);
      setNotice(res.message);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleDownloadReport = async () => {
    if (!campaignId) return;
    try {
      const { filename, content } = await downloadCampaignCsv(campaignId, "all");
      const blob = new Blob([content], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  };

  if (isLoading && !analytics) {
    return (
      <div className="h-48 animate-pulse border border-white/10 bg-[#0F0F11]" />
    );
  }

  const campaign = analytics?.campaign;
  if (!campaign) {
    return (
      <Alert variant="error" className="text-xs">
        {error || "Campaign not found."}
      </Alert>
    );
  }

  const isActive =
    campaign.status === "queued" ||
    campaign.status === "sending" ||
    campaign.status === "scheduled";
  const isDraft = campaign.status === "draft" || campaign.status === "validated";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border border-white/10 bg-[#0F0F11] p-6">
        <div>
          <Link
            to="/campaigns"
            className="inline-flex items-center gap-1.5 font-mono-light text-[11px] uppercase tracking-wider text-[#A1A1AA] hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Campaigns
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-light tracking-tight text-white">
              {campaign.campaign_name}
            </h1>
            <Badge variant={campaignStatusBadge(campaign.status)}>
              {campaign.status.replace(/_/g, " ").toUpperCase()}
            </Badge>
          </div>
          <p className="mt-1 text-xs font-light text-[#A1A1AA]">
            Sender: {campaign.sender_email || "Not set"} • Subject:{" "}
            {campaign.subject_template || "(No subject)"}
            {campaign.scheduled_at
              ? ` • Scheduled For: ${new Date(campaign.scheduled_at).toLocaleString()}`
              : ""}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadAll()}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
          {isDraft && (
            <Button asChild size="sm" variant="outline">
              <Link to={`/campaigns/${campaign.id}/edit`}>
                <Edit className="h-3.5 w-3.5" />
                Edit Campaign
              </Link>
            </Button>
          )}
          {isActive && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={actionBusy}
              onClick={() => void runAction(pauseCampaign)}
            >
              <Pause className="h-3.5 w-3.5" />
              Pause
            </Button>
          )}
          {campaign.status === "paused" && (
            <Button
              type="button"
              size="sm"
              disabled={actionBusy}
              onClick={() => void runAction(resumeCampaign)}
            >
              <Play className="h-3.5 w-3.5" />
              Resume
            </Button>
          )}
          {(isActive || campaign.status === "paused") && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={actionBusy}
              onClick={() => void runAction(cancelCampaign)}
            >
              <XCircle className="h-3.5 w-3.5 text-rose-400" />
              Cancel
            </Button>
          )}
          {campaign.failed_count > 0 && (
            <Button
              type="button"
              size="sm"
              disabled={actionBusy}
              onClick={() => void runAction(retryFailedCampaignRecipients)}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Retry Eligible Failed
            </Button>
          )}
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => void handleDownloadReport()}
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV Report
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="error" className="text-xs">
          {error}
        </Alert>
      )}
      {notice && (
        <Alert variant="info" className="text-xs">
          {notice}
        </Alert>
      )}

      <CampaignProgress analytics={analytics} />

      <RecipientDeliveryTable
        recipients={recipients}
        search={search}
        statusFilter={statusFilter}
        actionBusy={actionBusy}
        onSearchChange={(val) => {
          setPage(1);
          setSearch(val);
        }}
        onStatusFilterChange={(val) => {
          setPage(1);
          setStatusFilter(val);
        }}
        onPageChange={setPage}
        onRetryRecipient={(recipientId) =>
          void runAction((cid) => retrySingleCampaignRecipient(cid, recipientId))
        }
      />

      <PersonalizationPreview campaignId={campaign.id} refreshTrigger={0} />
    </div>
  );
}
