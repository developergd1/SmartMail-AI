import { useState } from "react";
import {
  Download,
  Edit3,
  Loader2,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getDocumentDownload } from "@/services/document.service";
import type { EmailHistoryDetailItem } from "@/types/emailHistory.types";
import { formatFileSize } from "@/utils/file";

interface EmailDetailModalProps {
  detail: EmailHistoryDetailItem | null;
  isLoading: boolean;
  isMutating: boolean;
  error: string | null;
  onClose: () => void;
  onEditInCompose: (detail: EmailHistoryDetailItem) => void;
  onRefreshDelivery: (emailId: string) => void;
  onDelete: (emailId: string) => void;
}

export function EmailDetailModal({
  detail,
  isLoading,
  isMutating,
  error,
  onClose,
  onEditInCompose,
  onRefreshDelivery,
  onDelete,
}: EmailDetailModalProps) {
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [downloadErr, setDownloadErr] = useState<string | null>(null);

  if (!detail && !isLoading && !error) return null;

  const handleDownloadAttachment = async (documentId: string) => {
    setDownloadingId(documentId);
    setDownloadErr(null);
    try {
      const res = await getDocumentDownload(documentId);
      window.open(res.data.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setDownloadErr(
        err instanceof Error
          ? err.message
          : "Attachment is unavailable for download."
      );
    } finally {
      setDownloadingId(null);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Email detail view"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-2 sm:p-4"
    >
      <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto border border-white/15 bg-[#0F0F11] p-4 space-y-5 sm:p-6">
        <div className="flex items-start justify-between gap-4 border-b border-white/10 pb-4">
          <div className="min-w-0">
            <p className="font-mono-light text-[10px] uppercase tracking-[0.18em] text-[#71717A]">
              EMAIL RECORD DETAIL
            </p>
            <h2 className="mt-1 truncate text-lg font-light text-white">
              {detail?.subject || "Loading email..."}
            </h2>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            aria-label="Close detail view"
            onClick={onClose}
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        {error && <Alert variant="error">{error}</Alert>}
        {downloadErr && <Alert variant="error">{downloadErr}</Alert>}

        {isLoading && !detail ? (
          <div className="flex items-center justify-center py-12 text-xs text-[#A1A1AA]">
            <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#6366F1]" />
            Loading email details...
          </div>
        ) : (
          detail && (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <Badge
                  variant={
                    detail.status === "sent"
                      ? "ok"
                      : detail.status === "failed"
                        ? "error"
                        : "accent"
                  }
                >
                  Status: {detail.status.toUpperCase()}
                </Badge>
                <Badge variant="neutral">
                  Delivery: {detail.delivery.status.toUpperCase()}
                </Badge>
                {detail.provider && (
                  <Badge variant="neutral">
                    Provider: {detail.provider.toUpperCase()}
                  </Badge>
                )}
              </div>

              {detail.error_message && (
                <Alert variant="error" className="text-xs">
                  {detail.error_code ? `[${detail.error_code}] ` : ""}
                  {detail.error_message}
                </Alert>
              )}

              <dl className="divide-y divide-white/[0.06] border border-white/10 bg-[#0A0A0A] text-xs">
                <div className="grid grid-cols-1 gap-0.5 px-3 py-2.5 sm:grid-cols-3 sm:gap-2 sm:px-4">
                  <dt className="text-[#71717A]">Sender</dt>
                  <dd className="break-words text-white sm:col-span-2">
                    {detail.sender_email || "Not selected"}
                    {detail.email_account_id
                      ? ` (Account: ${detail.email_account_id})`
                      : ""}
                  </dd>
                </div>
                <div className="grid grid-cols-1 gap-0.5 px-3 py-2.5 sm:grid-cols-3 sm:gap-2 sm:px-4">
                  <dt className="text-[#71717A]">To</dt>
                  <dd className="break-words text-white sm:col-span-2">
                    {detail.to.length > 0 ? detail.to.join(", ") : "—"}
                  </dd>
                </div>
                {detail.cc.length > 0 && (
                  <div className="grid grid-cols-1 gap-0.5 px-3 py-2.5 sm:grid-cols-3 sm:gap-2 sm:px-4">
                    <dt className="text-[#71717A]">CC</dt>
                    <dd className="break-words text-white sm:col-span-2">
                      {detail.cc.join(", ")}
                    </dd>
                  </div>
                )}
                {(detail.bcc_count > 0 || (detail.bcc && detail.bcc.length > 0)) && (
                  <div className="grid grid-cols-1 gap-0.5 px-3 py-2.5 sm:grid-cols-3 sm:gap-2 sm:px-4">
                    <dt className="text-[#71717A]">BCC</dt>
                    <dd className="break-words text-white sm:col-span-2">
                      {detail.bcc && detail.bcc.length > 0
                        ? detail.bcc.join(", ")
                        : `${detail.bcc_count} hidden BCC recipient(s)`}
                    </dd>
                  </div>
                )}
                <div className="grid grid-cols-1 gap-0.5 px-3 py-2.5 sm:grid-cols-3 sm:gap-2 sm:px-4">
                  <dt className="text-[#71717A]">Provider Message ID</dt>
                  <dd className="break-all font-mono-light text-white sm:col-span-2">
                    {detail.provider_message_id || "—"}
                  </dd>
                </div>
                <div className="grid grid-cols-1 gap-0.5 px-3 py-2.5 sm:grid-cols-3 sm:gap-2 sm:px-4">
                  <dt className="text-[#71717A]">Timestamps</dt>
                  <dd className="break-words text-white sm:col-span-2">
                    Created: {new Date(detail.created_at).toLocaleString()}
                    {detail.sent_at
                      ? ` • Sent: ${new Date(detail.sent_at).toLocaleString()}`
                      : ""}
                  </dd>
                </div>
              </dl>

              <div className="space-y-2">
                <p className="font-mono-light text-[10px] uppercase tracking-[0.16em] text-[#71717A]">
                  EMAIL CONTENT
                </p>
                {detail.body_type === "html" && detail.body_content ? (
                  <iframe
                    title="Email content preview"
                    sandbox=""
                    srcDoc={detail.body_content}
                    className="h-56 w-full border border-white/10 bg-white"
                  />
                ) : (
                  <pre className="max-h-56 overflow-auto whitespace-pre-wrap border border-white/10 bg-[#0A0A0A] p-4 text-xs font-light text-white">
                    {detail.body_content || detail.body_preview || "(Empty body)"}
                  </pre>
                )}
              </div>

              {detail.attachments.length > 0 && (
                <div className="space-y-2">
                  <p className="font-mono-light text-[10px] uppercase tracking-[0.16em] text-[#71717A]">
                    ATTACHMENTS ({detail.attachments.length})
                  </p>
                  <ul className="divide-y divide-white/[0.06] border border-white/10 bg-[#0A0A0A]">
                    {detail.attachments.map((att) => (
                      <li
                        key={att.document_id}
                        className="flex flex-col items-start justify-between gap-2.5 px-3 py-2.5 text-xs sm:flex-row sm:items-center sm:gap-3 sm:px-4"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-white">{att.filename}</p>
                          <p className="font-mono-light text-[11px] text-[#71717A]">
                            {att.mime_type} •{" "}
                            {att.size > 0 ? formatFileSize(att.size) : "Stored"}{" "}
                            • {att.storage_provider}
                          </p>
                        </div>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={downloadingId === att.document_id}
                          onClick={() =>
                            void handleDownloadAttachment(att.document_id)
                          }
                        >
                          <Download className="h-3.5 w-3.5" />
                          Download
                        </Button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/10 pt-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => onEditInCompose(detail)}
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                    {detail.status === "draft"
                      ? "Edit Draft in Compose"
                      : "Use as Template in Compose"}
                  </Button>
                  {detail.status === "sent" && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isMutating}
                      onClick={() => onRefreshDelivery(detail.email_id)}
                    >
                      <RefreshCw
                        className={`h-3.5 w-3.5 ${isMutating ? "animate-spin" : ""}`}
                      />
                      Check Delivery
                    </Button>
                  )}
                </div>

                {!confirmDelete ? (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={isMutating}
                    onClick={() => setConfirmDelete(true)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                    Delete
                  </Button>
                ) : (
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isMutating}
                      onClick={() => setConfirmDelete(false)}
                    >
                      Cancel
                    </Button>
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      disabled={isMutating}
                      onClick={() => onDelete(detail.email_id)}
                    >
                      Confirm Delete
                    </Button>
                  </div>
                )}
              </div>
            </>
          )
        )}
      </div>
    </div>
  );
}
