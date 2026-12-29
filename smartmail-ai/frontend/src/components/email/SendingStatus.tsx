import { useState } from "react";
import { Check, CheckCircle2, Copy, Loader2, RefreshCw } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type {
  BulkEmailJobStatusData,
  EmailSendData,
  EmailSendingStatusData,
} from "@/types/email.types";

interface SendingStatusProps {
  isSending: boolean;
  isCheckingStatus: boolean;
  error: string | null;
  result: EmailSendData | null;
  bulkJob?: BulkEmailJobStatusData | null;
  statusDetail: EmailSendingStatusData | null;
  onRefreshStatus: (emailId: string) => void;
  onCancelScheduled?: (emailId: string) => void;
}

export function SendingStatus({
  isSending,
  isCheckingStatus,
  error,
  result,
  bulkJob,
  statusDetail,
  onRefreshStatus,
  onCancelScheduled,
}: SendingStatusProps) {
  const [copiedFailed, setCopiedFailed] = useState(false);

  if (bulkJob) {
    const progressPct =
      bulkJob.total_batches > 0
        ? Math.min(
            100,
            Math.round((bulkJob.batches_completed / bulkJob.total_batches) * 100)
          )
        : 0;
    const isActive = bulkJob.status === "processing";
    const isQueued = bulkJob.status === "queued";
    const hasFailures = bulkJob.recipients_failed > 0;

    return (
      <div className="space-y-3">
        {error && <Alert variant="error">{error}</Alert>}
        <div
          className={`border p-4 space-y-3 ${
            bulkJob.status === "failed"
              ? "border-red-500/30 bg-red-500/10"
              : bulkJob.status === "partially_failed"
                ? "border-amber-500/30 bg-amber-500/10"
                : "border-emerald-500/30 bg-emerald-500/10"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-sm text-white">
              {isActive ? (
                <Loader2 className="h-4 w-4 animate-spin text-[#6366F1]" />
              ) : (
                <CheckCircle2
                  className={`h-4 w-4 ${hasFailures ? "text-amber-400" : "text-emerald-400"}`}
                />
              )}
              <span>
                {isActive
                  ? `Sending bulk email via ${bulkJob.provider.toUpperCase()} (${bulkJob.batches_completed}/${bulkJob.total_batches} batches)...`
                  : isQueued
                    ? `Bulk email scheduled across ${bulkJob.total_batches} batches.`
                    : bulkJob.status === "completed"
                      ? `Bulk email sent to ${bulkJob.recipients_sent.toLocaleString()} recipients via ${bulkJob.provider.toUpperCase()}.`
                      : `Bulk dispatch finished: ${bulkJob.recipients_sent.toLocaleString()} sent, ${bulkJob.recipients_failed.toLocaleString()} failed.`}
              </span>
              <Badge
                variant={
                  bulkJob.status === "completed"
                    ? "ok"
                    : bulkJob.status === "failed"
                      ? "error"
                      : "accent"
                }
              >
                {bulkJob.status.replace("_", " ").toUpperCase()}
              </Badge>
            </div>
            <span className="font-mono-light text-xs text-[#D4D4D8]">
              {progressPct}%
            </span>
          </div>

          <div className="h-1.5 w-full overflow-hidden bg-white/10">
            <div
              className="h-full bg-[#6366F1] transition-[width] duration-300"
              style={{ width: `${progressPct}%` }}
            />
          </div>

          <div className="grid grid-cols-2 gap-2 text-xs text-[#A1A1AA] sm:grid-cols-4">
            <div>
              <span className="block text-[10px] uppercase tracking-wider text-[#71717A]">
                Total
              </span>
              <span className="text-white">
                {bulkJob.total_recipients.toLocaleString()}
              </span>
            </div>
            <div>
              <span className="block text-[10px] uppercase tracking-wider text-[#71717A]">
                Sent
              </span>
              <span className="text-emerald-400">
                {bulkJob.recipients_sent.toLocaleString()}
              </span>
            </div>
            <div>
              <span className="block text-[10px] uppercase tracking-wider text-[#71717A]">
                Failed
              </span>
              <span className={hasFailures ? "text-red-400" : "text-white"}>
                {bulkJob.recipients_failed.toLocaleString()}
              </span>
            </div>
            <div>
              <span className="block text-[10px] uppercase tracking-wider text-[#71717A]">
                Batches
              </span>
              <span className="text-white">
                {bulkJob.batches_completed} / {bulkJob.total_batches}
              </span>
            </div>
          </div>

          {isActive && (
            <p className="text-[11px] text-[#D4D4D8]">
              Paced 1-to-1 dispatch active to stay within {bulkJob.provider.toUpperCase()} rate limits — automatic retry enabled if throttled.
            </p>
          )}

          {!isActive && bulkJob.failed_recipients && bulkJob.failed_recipients.length > 0 && (
            <div className="space-y-2 border-t border-white/10 pt-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-medium text-amber-200">
                  Unsent / Failed Recipients ({bulkJob.failed_recipients.length}) — copy to resend only these without duplicating sent emails:
                </span>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    void navigator.clipboard
                      ?.writeText(bulkJob.failed_recipients!.join(", "))
                      .then(() => {
                        setCopiedFailed(true);
                        window.setTimeout(() => setCopiedFailed(false), 1800);
                      })
                      .catch(() => {});
                  }}
                >
                  {copiedFailed ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-emerald-400" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      Copy Failed Emails
                    </>
                  )}
                </Button>
              </div>
              <textarea
                readOnly
                aria-label="Failed recipient email addresses"
                rows={3}
                value={bulkJob.failed_recipients.join(", ")}
                className="w-full border border-white/15 bg-[#0A0A0A] p-2.5 font-mono-light text-[11px] text-[#E4E4E7] focus:outline-none"
              />
            </div>
          )}
        </div>
      </div>
    );
  }

  if (isSending) {
    return (
      <Alert className="text-xs">
        <div className="flex items-center gap-2">
          <Loader2 className="h-4 w-4 animate-spin text-[#6366F1]" />
          <span>Submitting email through your connected provider...</span>
        </div>
      </Alert>
    );
  }

  if (error) {
    return <Alert variant="error">{error}</Alert>;
  }

  if (!result) return null;

  const activeStatus = statusDetail?.status ?? result.status;
  const scheduledFor = statusDetail?.scheduled_at ?? result.scheduled_at;
  const timestamp = statusDetail?.sent_at ?? result.sent_at ?? scheduledFor;
  const isQueued = activeStatus === "queued";

  return (
    <div className="border border-emerald-500/30 bg-emerald-500/10 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm text-emerald-200">
          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          <span>
            {isQueued
              ? `Email scheduled for ${scheduledFor ? new Date(scheduledFor).toLocaleString() : "later delivery"} via ${result.provider.toUpperCase()}.`
              : `Email accepted by ${result.provider.toUpperCase()} for delivery.`}
          </span>
          <Badge variant={isQueued ? "accent" : "ok"}>
            {activeStatus.toUpperCase()}
          </Badge>
        </div>
        <div className="flex items-center gap-2">
          {isQueued && onCancelScheduled && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isCheckingStatus}
              onClick={() => onCancelScheduled(result.email_id)}
            >
              Cancel Schedule
            </Button>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isCheckingStatus}
            onClick={() => onRefreshStatus(result.email_id)}
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${isCheckingStatus ? "animate-spin" : ""}`}
            />
            Check Status
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-2 text-xs text-[#A1A1AA] sm:grid-cols-3">
        <div>
          <span className="block text-[10px] uppercase tracking-wider text-[#71717A]">
            Tracking ID
          </span>
          <span className="font-mono-light text-white">{result.email_id}</span>
        </div>
        <div>
          <span className="block text-[10px] uppercase tracking-wider text-[#71717A]">
            Recipients
          </span>
          <span className="text-white">{result.recipient_count}</span>
        </div>
        <div>
          <span className="block text-[10px] uppercase tracking-wider text-[#71717A]">
            {isQueued ? "Scheduled For" : "Submitted At"}
          </span>
          <span className="text-white">
            {timestamp ? new Date(timestamp).toLocaleString() : "—"}
          </span>
        </div>
      </div>
    </div>
  );
}
