import { Loader2, Send, ShieldCheck } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { EmailAccount } from "@/types/emailAccount";

interface SendConfirmationDialogProps {
  isOpen: boolean;
  isSending: boolean;
  senderAccount: EmailAccount | undefined;
  recipientCount: number;
  sendIndividually?: boolean;
  subject: string;
  attachmentCount: number;
  scheduledAt?: string;
  onCancel: () => void;
  onConfirm: () => void;
}

export function SendConfirmationDialog({
  isOpen,
  isSending,
  senderAccount,
  recipientCount,
  sendIndividually,
  subject,
  attachmentCount,
  scheduledAt,
  onCancel,
  onConfirm,
}: SendConfirmationDialogProps) {
  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="send-confirm-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-3 sm:p-4"
    >
      <div className="w-full max-w-md border border-white/15 bg-[#0F0F11] p-4 space-y-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center border border-[#6366F1]/40 bg-[#6366F1]/10">
            <ShieldCheck className="h-4 w-4 text-[#6366F1]" />
          </span>
          <div>
            <p className="font-mono-light text-[10px] uppercase tracking-[0.18em] text-[#71717A]">
              CONFIRM DELIVERY
            </p>
            <h2
              id="send-confirm-title"
              className="mt-1 text-lg font-light text-white"
            >
              Confirm Sending Email
            </h2>
          </div>
        </div>

        <dl className="divide-y divide-white/[0.06] border border-white/10 bg-[#0A0A0A] text-xs">
          <div className="flex flex-col gap-0.5 px-3 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4 sm:px-4">
            <dt className="shrink-0 text-[#71717A]">Sender Account</dt>
            <dd className="break-all text-white sm:truncate sm:text-right">
              {senderAccount
                ? `${senderAccount.email_address} (${senderAccount.provider.toUpperCase()})`
                : "Not selected"}
            </dd>
          </div>
          <div className="flex items-center justify-between gap-4 px-3 py-2.5 sm:px-4">
            <dt className="text-[#71717A]">Recipients</dt>
            <dd className="text-white">{recipientCount}</dd>
          </div>
          {recipientCount > 1 && (
            <div className="flex items-center justify-between gap-4 px-3 py-2.5 sm:px-4">
              <dt className="text-[#71717A]">Delivery Mode</dt>
              <dd className="text-right text-white">
                {sendIndividually ? "1-to-1 Separate Emails" : "Single Group Email"}
              </dd>
            </div>
          )}
          <div className="flex flex-col gap-0.5 px-3 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4 sm:px-4">
            <dt className="shrink-0 text-[#71717A]">Subject</dt>
            <dd className="break-words text-white sm:max-w-[240px] sm:truncate sm:text-right">
              {subject}
            </dd>
          </div>
          <div className="flex items-center justify-between gap-4 px-3 py-2.5 sm:px-4">
            <dt className="text-[#71717A]">Attachments</dt>
            <dd className="text-white">{attachmentCount}</dd>
          </div>
          <div className="flex items-center justify-between gap-4 px-3 py-2.5 sm:px-4">
            <dt className="text-[#71717A]">Dispatch Time</dt>
            <dd className="text-right text-white">
              {scheduledAt ? new Date(scheduledAt).toLocaleString() : "Send Immediately"}
            </dd>
          </div>
        </dl>

        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end sm:gap-3">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isSending}
            onClick={onCancel}
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={isSending}
            onClick={onConfirm}
          >
            {isSending ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Sending...
              </>
            ) : (
              <>
                <Send className="h-3.5 w-3.5" />
                {scheduledAt ? "Confirm & Schedule" : "Confirm & Send"}
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}
