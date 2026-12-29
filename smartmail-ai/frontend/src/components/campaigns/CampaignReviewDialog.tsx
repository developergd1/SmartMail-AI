import { useState } from "react";
import { AlertTriangle, Send, X } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type {
  CampaignItem,
  CampaignValidationSummary,
} from "@/types/campaign.types";

interface CampaignReviewDialogProps {
  open: boolean;
  campaign: CampaignItem;
  validation: CampaignValidationSummary | null;
  scheduledAt: string;
  submitError?: string | null;
  isSubmitting: boolean;
  onScheduledAtChange: (value: string) => void;
  onClose: () => void;
  onConfirmSend: () => Promise<void>;
}

export function CampaignReviewDialog({
  open,
  campaign,
  validation,
  scheduledAt,
  submitError,
  isSubmitting,
  onScheduledAtChange,
  onClose,
  onConfirmSend,
}: CampaignReviewDialogProps) {
  const [permissionChecked, setPermissionChecked] = useState(false);
  const [sendChecked, setSendChecked] = useState(false);

  if (!open) return null;

  const hasErrors =
    !validation?.ready_to_send ||
    (validation?.warnings ?? []).some((w) => w.severity === "error");

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Confirm Bulk Campaign Delivery"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
    >
      <div className="w-full max-w-lg border border-white/15 bg-[#0F0F11] p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-white/10 pb-3">
          <h2 className="text-base font-normal text-white">
            Review & Confirm Bulk Campaign
          </h2>
          <button
            type="button"
            aria-label="Close confirmation dialog"
            onClick={onClose}
            className="text-[#71717A] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-2 border border-white/10 bg-[#0A0A0A] p-4 text-xs font-light text-[#A1A1AA]">
          <p>
            Campaign: <span className="text-white">{campaign.campaign_name}</span>
          </p>
          <p>
            Sender Account:{" "}
            <span className="text-white">
              {campaign.sender_email || "Not selected"} (
              {campaign.sender_provider?.toUpperCase() || "—"})
            </span>
          </p>
          <p>
            Sending Mode:{" "}
            <span className="text-indigo-300">
              {campaign.sending_mode === "bcc_bulk"
                ? "BCC Bulk Sending"
                : "Individual Bulk Sending (1 separate email per recipient)"}
            </span>
          </p>
          <p>
            Subject Template:{" "}
            <span className="text-white">{campaign.subject_template || "—"}</span>
          </p>
          <p>
            Selected Valid Recipients:{" "}
            <span className="text-emerald-400">
              {validation?.selected_count ?? campaign.selected_recipients}
            </span>{" "}
            / Total Imported: {validation?.total_rows ?? campaign.total_recipients}{" "}
            (Invalid: {validation?.invalid_emails ?? campaign.invalid_recipients},
            Duplicate: {validation?.duplicate_emails ?? campaign.duplicate_recipients})
          </p>
          <p>
            Attachments:{" "}
            <span className="text-white">{campaign.attachment_ids.length}</span>{" "}
            • Batch Size: {campaign.batch_size} • Rate Limit: {campaign.rate_per_minute}/min
          </p>
          <p>
            Dispatch Schedule:{" "}
            <span className="text-indigo-300">
              {scheduledAt ? new Date(scheduledAt).toLocaleString() : "Send Immediately"}
            </span>
          </p>
        </div>

        <div className="space-y-1.5">
          <label
            htmlFor="dialog-schedule-time"
            className="block text-xs font-light text-[#A1A1AA]"
          >
            Schedule Send Time (Optional — leave blank to send immediately)
          </label>
          <input
            id="dialog-schedule-time"
            type="datetime-local"
            value={scheduledAt}
            onChange={(e) => onScheduledAtChange(e.target.value)}
            className="h-9 w-full border border-white/10 bg-[#0A0A0A] px-3 text-xs font-light text-white"
          />
        </div>

        {submitError && (
          <Alert variant="error" className="text-xs">
            {submitError}
          </Alert>
        )}

        {(validation?.warnings ?? []).length > 0 && (
          <div className="space-y-2">
            {validation?.warnings.map((w, idx) => (
              <Alert
                key={idx}
                variant={w.severity === "error" ? "error" : "info"}
                className="text-xs"
              >
                <span className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{w.message}</span>
                </span>
              </Alert>
            ))}
          </div>
        )}

        <div className="space-y-2.5 border-t border-white/10 pt-3 text-xs font-light text-[#A1A1AA]">
          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              checked={permissionChecked}
              onChange={(e) => setPermissionChecked(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[#6366F1]"
            />
            <span>
              I confirm that I have explicit permission/consent to contact the imported recipients and comply with applicable anti-spam requirements.
            </span>
          </label>
          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              checked={sendChecked}
              onChange={(e) => setSendChecked(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[#6366F1]"
            />
            <span>
              Queue this campaign for controlled background sending. Once accepted by the email provider, emails cannot be recalled.
            </span>
          </label>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" size="sm" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={
              hasErrors ||
              !permissionChecked ||
              !sendChecked ||
              isSubmitting
            }
            onClick={() => void onConfirmSend()}
          >
            <Send className="h-3.5 w-3.5" />
            {isSubmitting
              ? scheduledAt
                ? "Scheduling Campaign..."
                : "Queueing Campaign..."
              : scheduledAt
                ? "Confirm & Schedule Campaign"
                : "Confirm & Queue Campaign"}
          </Button>
        </div>
      </div>
    </div>
  );
}
