import { useCallback, useEffect, useState } from "react";
import { Download, Plus, Search, Trash2 } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  addManualCampaignRecipient,
  bulkCampaignRecipientAction,
  downloadCampaignCsv,
  listCampaignRecipients,
} from "@/services/campaign.service";
import type {
  CampaignItem,
  CampaignRecipientPage,
} from "@/types/campaign.types";

interface RecipientPreviewTableProps {
  campaignId: string;
  refreshKey: number;
  editable?: boolean;
  onCampaignChanged?: (camp: CampaignItem) => void;
  onRecipientsMutated?: () => void;
}

export function RecipientPreviewTable({
  campaignId,
  refreshKey,
  editable = true,
  onCampaignChanged,
  onRecipientsMutated,
}: RecipientPreviewTableProps) {
  const [data, setData] = useState<CampaignRecipientPage | null>(null);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [validationFilter, setValidationFilter] = useState("all");
  const [sortBy, setSortBy] = useState("row_number");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("asc");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [manualEmail, setManualEmail] = useState("");
  const [manualName, setManualName] = useState("");
  const [manualCompany, setManualCompany] = useState("");

  const fetchPage = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await listCampaignRecipients(campaignId, {
        page,
        limit: 15,
        search,
        validation_status: validationFilter,
        sort_by: sortBy,
        sort_order: sortOrder,
      });
      setData(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load recipients.");
    } finally {
      setIsLoading(false);
    }
  }, [campaignId, page, search, validationFilter, sortBy, sortOrder]);

  useEffect(() => {
    void fetchPage();
  }, [fetchPage, refreshKey]);

  const handleToggleSelect = async (id: string, currentlySelected: boolean) => {
    try {
      const res = await bulkCampaignRecipientAction(
        campaignId,
        [id],
        currentlySelected ? "deselect" : "select"
      );
      onCampaignChanged?.(res.data);
      onRecipientsMutated?.();
      await fetchPage();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    }
  };

  const handleRemove = async (id: string) => {
    try {
      const res = await bulkCampaignRecipientAction(campaignId, [id], "remove");
      onCampaignChanged?.(res.data);
      onRecipientsMutated?.();
      await fetchPage();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove recipient.");
    }
  };

  const handleAddManual = async () => {
    if (!manualEmail.trim()) return;
    setError(null);
    try {
      await addManualCampaignRecipient(campaignId, {
        email: manualEmail.trim(),
        name: manualName.trim() || null,
        company: manualCompany.trim() || null,
      });
      setManualEmail("");
      setManualName("");
      setManualCompany("");
      onRecipientsMutated?.();
      await fetchPage();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add recipient.");
    }
  };

  const handleExport = async (mode: "clean" | "invalid" | "all") => {
    try {
      const { filename, content } = await downloadCampaignCsv(campaignId, mode);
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

  return (
    <div className="border border-white/10 bg-[#0F0F11] p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-normal text-white">
            Recipient Management ({data?.total.toLocaleString() ?? 0})
          </h3>
          <p className="text-xs font-light text-[#A1A1AA]">
            Paginated workspace view; only selected valid recipients enter sending.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void handleExport("clean")}
          >
            <Download className="h-3.5 w-3.5" />
            Clean CSV
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void handleExport("invalid")}
          >
            <Download className="h-3.5 w-3.5" />
            Invalid CSV
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="error" className="text-xs">
          {error}
        </Alert>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#71717A]" />
          <Input
            placeholder="Search recipients by email, name, company..."
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            className="pl-9"
          />
        </div>
        <select
          aria-label="Filter recipients by validation"
          value={validationFilter}
          onChange={(e) => {
            setPage(1);
            setValidationFilter(e.target.value);
          }}
          className="h-10 border border-white/10 bg-[#0A0A0A] px-3 text-xs font-light text-white"
        >
          <option value="all">All Validation Statuses</option>
          <option value="valid">Valid</option>
          <option value="invalid">Invalid</option>
          <option value="duplicate">Duplicate</option>
          <option value="missing_email">Missing Email</option>
          <option value="suppressed">Suppressed</option>
        </select>
        <select
          aria-label="Sort recipients"
          value={`${sortBy}:${sortOrder}`}
          onChange={(e) => {
            const [sb, so] = e.target.value.split(":");
            setSortBy(sb);
            setSortOrder(so as "asc" | "desc");
          }}
          className="h-10 border border-white/10 bg-[#0A0A0A] px-3 text-xs font-light text-white"
        >
          <option value="row_number:asc">Row Order (Asc)</option>
          <option value="normalized_email:asc">Email (A–Z)</option>
          <option value="name:asc">Name (A–Z)</option>
          <option value="validation_status:asc">Validation Status</option>
        </select>
      </div>

      {editable && (
        <div className="grid grid-cols-1 gap-2 border border-white/10 bg-[#0A0A0A] p-3 sm:grid-cols-4">
          <Input
            placeholder="Add email manually..."
            value={manualEmail}
            onChange={(e) => setManualEmail(e.target.value)}
          />
          <Input
            placeholder="Name (optional)"
            value={manualName}
            onChange={(e) => setManualName(e.target.value)}
          />
          <Input
            placeholder="Company (optional)"
            value={manualCompany}
            onChange={(e) => setManualCompany(e.target.value)}
          />
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void handleAddManual()}
          >
            <Plus className="h-3.5 w-3.5" />
            Add Recipient
          </Button>
        </div>
      )}

      <div className="overflow-x-auto border border-white/10 bg-[#0A0A0A]">
        <table className="w-full text-left text-xs font-light text-[#A1A1AA]">
          <thead className="border-b border-white/10 bg-[#18181B] font-mono-light text-[11px] uppercase text-[#71717A]">
            <tr>
              {editable && <th className="px-3 py-2.5">Use</th>}
              <th className="px-3 py-2.5">Name</th>
              <th className="px-3 py-2.5">Email</th>
              <th className="px-3 py-2.5">Company</th>
              <th className="px-3 py-2.5">Designation</th>
              <th className="px-3 py-2.5">Validation</th>
              {editable && <th className="px-3 py-2.5 text-right">Remove</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.06]">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-[#71717A]">
                  Loading recipients...
                </td>
              </tr>
            ) : !data || data.items.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-[#71717A]">
                  No matching recipients found.
                </td>
              </tr>
            ) : (
              data.items.map((item) => (
                <tr key={item.id}>
                  {editable && (
                    <td className="px-3 py-2.5">
                      <input
                        type="checkbox"
                        disabled={item.validation_status !== "valid"}
                        checked={item.selected}
                        aria-label={`Select ${item.normalized_email || item.id}`}
                        onChange={() =>
                          void handleToggleSelect(item.id, item.selected)
                        }
                        className="h-3.5 w-3.5 accent-[#6366F1]"
                      />
                    </td>
                  )}
                  <td className="px-3 py-2.5 text-white">{item.name || "—"}</td>
                  <td className="px-3 py-2.5">
                    {item.raw_email || item.normalized_email || "—"}
                  </td>
                  <td className="px-3 py-2.5">{item.company || "—"}</td>
                  <td className="px-3 py-2.5">{item.designation || "—"}</td>
                  <td className="px-3 py-2.5">
                    <Badge
                      variant={
                        item.validation_status === "valid"
                          ? "ok"
                          : item.validation_status === "duplicate"
                            ? "neutral"
                            : "error"
                      }
                    >
                      {item.validation_status.replace(/_/g, " ")}
                    </Badge>
                  </td>
                  {editable && (
                    <td className="px-3 py-2.5 text-right">
                      <button
                        type="button"
                        aria-label={`Remove recipient ${item.normalized_email || item.id}`}
                        onClick={() => void handleRemove(item.id)}
                        className="text-[#71717A] hover:text-rose-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  )}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {data && data.total_pages > 1 && (
        <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
          <span>
            Page {data.page} of {data.total_pages}
          </span>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={data.page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={data.page >= data.total_pages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
