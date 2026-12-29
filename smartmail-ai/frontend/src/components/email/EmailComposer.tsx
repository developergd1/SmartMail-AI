import { useEffect, useMemo, useRef, useState } from "react";
import { Code2, Eye, FileSpreadsheet, Save, Send, Sparkles } from "lucide-react";

import { AttachmentPicker } from "@/components/email/AttachmentPicker";
import { EmailAccountSelector } from "@/components/email/EmailAccountSelector";
import {
  parseRecipientInput,
  RecipientInput,
} from "@/components/email/RecipientInput";
import { SendConfirmationDialog } from "@/components/email/SendConfirmationDialog";
import { SendingStatus } from "@/components/email/SendingStatus";
import {
  SpreadsheetRecipientPicker,
} from "@/components/email/SpreadsheetRecipientPicker";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useTheme } from "@/contexts/ThemeContext";
import { useEmailSending } from "@/hooks/useEmailSending";
import { extractRecipientsFromFile } from "@/services/aiAssistant.service";
import { listEmailAccounts } from "@/services/emailAccount.service";
import {
  createEmailDraft,
  updateEmailDraft,
} from "@/services/emailHistory.service";
import { findUnfilledPlaceholders } from "@/utils/validation";
import type { AiRecipientExtractData } from "@/types/aiAssistant.types";
import type { ValidatedAttachmentItem } from "@/types/document";
import type {
  AiTransferredDraft,
  EmailBodyType,
} from "@/types/email.types";
import type { EmailAccount } from "@/types/emailAccount";

export interface ComposeDraftPrefill {
  draftId?: string;
  emailAccountId?: string;
  to: string[];
  cc: string[];
  bcc: string[];
  subject: string;
  body: string;
  bodyType: EmailBodyType;
  attachments: ValidatedAttachmentItem[];
}

interface EmailComposerProps {
  initialDraft?: AiTransferredDraft | null;
  composeDraft?: ComposeDraftPrefill | null;
}

function generateIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `send-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function EmailComposer({
  initialDraft,
  composeDraft,
}: EmailComposerProps) {
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [accountsLoading, setAccountsLoading] = useState(true);
  const [accountsError, setAccountsError] = useState<string | null>(null);
  const [selectedAccountId, setSelectedAccountId] = useState(
    composeDraft?.emailAccountId ?? ""
  );
  const [draftId, setDraftId] = useState<string | undefined>(
    composeDraft?.draftId
  );

  const [toInput, setToInput] = useState(
    composeDraft?.to.join(", ") ?? ""
  );
  const [ccInput, setCcInput] = useState(
    composeDraft?.cc.join(", ") ?? ""
  );
  const [bccInput, setBccInput] = useState(
    composeDraft?.bcc.join(", ") ?? ""
  );
  const [showCc, setShowCc] = useState(Boolean(composeDraft?.cc.length));
  const [showBcc, setShowBcc] = useState(Boolean(composeDraft?.bcc.length));

  const sheetInputRef = useRef<HTMLInputElement | null>(null);
  const [isUploadingSheet, setIsUploadingSheet] = useState(false);
  const [sheetUploadError, setSheetUploadError] = useState<string | null>(null);
  const [sheetExtractResult, setSheetExtractResult] =
    useState<AiRecipientExtractData | null>(null);
  const [selectedSheetEmails, setSelectedSheetEmails] = useState<string[]>([]);
  const [sheetTargetField, setSheetTargetField] = useState<"to" | "bcc">("to");
  const [sendIndividually, setSendIndividually] = useState(true);

  const [subject, setSubject] = useState(
    composeDraft?.subject ?? initialDraft?.subject ?? ""
  );
  const [body, setBody] = useState(
    composeDraft?.body ?? initialDraft?.body ?? ""
  );
  const [bodyType, setBodyType] = useState<EmailBodyType>(
    composeDraft?.bodyType ?? initialDraft?.body_type ?? "text"
  );
  const [messageView, setMessageView] = useState<"write" | "preview">("write");
  const [aiDraftLoaded, setAiDraftLoaded] = useState(Boolean(initialDraft));
  const { theme } = useTheme();

  const [attachments, setAttachments] = useState<ValidatedAttachmentItem[]>(
    composeDraft?.attachments ?? initialDraft?.attachments ?? []
  );
  const [validationError, setValidationError] = useState<string | null>(null);
  const [draftNotice, setDraftNotice] = useState<string | null>(null);
  const [isSavingDraft, setIsSavingDraft] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [scheduledAtInput, setScheduledAtInput] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() =>
    generateIdempotencyKey()
  );

  const {
    isSending,
    isCheckingStatus,
    sendError,
    sendResult,
    bulkJob,
    statusDetail,
    submitSend,
    submitBulkSend,
    refreshStatus,
    cancelScheduled,
    resetFeedback,
  } = useEmailSending();

  useEffect(() => {
    if (composeDraft) {
      setDraftId(composeDraft.draftId);
      if (composeDraft.emailAccountId) {
        setSelectedAccountId(composeDraft.emailAccountId);
      }
      setToInput(composeDraft.to.join(", "));
      setCcInput(composeDraft.cc.join(", "));
      setBccInput(composeDraft.bcc.join(", "));
      setShowCc(composeDraft.cc.length > 0);
      setShowBcc(composeDraft.bcc.length > 0);
      setSubject(composeDraft.subject);
      setBody(composeDraft.body);
      setBodyType(composeDraft.bodyType);
      setAttachments(composeDraft.attachments);
    }
  }, [composeDraft]);

  useEffect(() => {
    if (initialDraft) {
      setSubject(initialDraft.subject);
      setBody(initialDraft.body);
      if (initialDraft.body_type) {
        setBodyType(initialDraft.body_type);
      }
      if (initialDraft.attachments && initialDraft.attachments.length > 0) {
        setAttachments((prev) => {
          const existingIds = new Set(prev.map((item) => item.document_id));
          return [
            ...prev,
            ...initialDraft.attachments!.filter(
              (item) => !existingIds.has(item.document_id)
            ),
          ];
        });
      }
      setAiDraftLoaded(true);
    }
  }, [initialDraft]);

  useEffect(() => {
    let active = true;
    async function loadAccounts() {
      setAccountsLoading(true);
      setAccountsError(null);
      try {
        const res = await listEmailAccounts();
        if (!active) return;
        const items = res.data || [];
        setAccounts(items);
        if (!composeDraft?.emailAccountId) {
          const preferred =
            items.find(
              (acc) => acc.is_default && acc.account_status === "connected"
            ) ??
            items.find((acc) => acc.account_status === "connected") ??
            items.find((acc) => acc.account_status !== "disconnected");
          if (preferred) {
            setSelectedAccountId(preferred.id);
          }
        }
      } catch (err) {
        if (!active) return;
        setAccountsError(
          err instanceof Error
            ? err.message
            : "Unable to load connected email accounts."
        );
      } finally {
        if (active) setAccountsLoading(false);
      }
    }
    void loadAccounts();
    return () => {
      active = false;
    };
  }, []);

  const selectedAccount = useMemo(
    () => accounts.find((acc) => acc.id === selectedAccountId),
    [accounts, selectedAccountId]
  );

  const toParsed = useMemo(() => parseRecipientInput(toInput), [toInput]);
  const ccParsed = useMemo(() => parseRecipientInput(ccInput), [ccInput]);
  const bccParsed = useMemo(() => parseRecipientInput(bccInput), [bccInput]);

  const finalTo = useMemo(
    () =>
      sheetTargetField === "to"
        ? Array.from(new Set([...toParsed.valid, ...selectedSheetEmails]))
        : toParsed.valid,
    [toParsed.valid, selectedSheetEmails, sheetTargetField]
  );

  const finalBcc = useMemo(
    () =>
      sheetTargetField === "bcc"
        ? Array.from(new Set([...bccParsed.valid, ...selectedSheetEmails]))
        : bccParsed.valid,
    [bccParsed.valid, selectedSheetEmails, sheetTargetField]
  );

  const totalUniqueRecipients = useMemo(() => {
    const unique = new Set([
      ...finalTo,
      ...ccParsed.valid,
      ...finalBcc,
    ]);
    return unique.size;
  }, [finalTo, ccParsed.valid, finalBcc]);

  const handleSheetUpload = async (file: File | undefined) => {
    if (!file) return;
    setSheetUploadError(null);
    setValidationError(null);
    setIsUploadingSheet(true);
    try {
      const res = await extractRecipientsFromFile(file);
      setSheetExtractResult(res.data);
      const autoSelected = res.data.recipients.map((item) => item.email);
      setSelectedSheetEmails(autoSelected);
    } catch (err) {
      setSheetUploadError(
        err instanceof Error
          ? err.message
          : "Failed to parse uploaded Excel or CSV file."
      );
    } finally {
      setIsUploadingSheet(false);
    }
  };

  const handleOpenConfirm = () => {
    setValidationError(null);
    resetFeedback();

    if (!selectedAccountId || !selectedAccount) {
      setValidationError(
        "Please connect and select an active email account before sending."
      );
      return;
    }
    if (selectedAccount.account_status === "reconnect_required") {
      setValidationError(
        "The selected account requires reauthorization in Settings."
      );
      return;
    }
    if (
      toParsed.invalid.length > 0 ||
      ccParsed.invalid.length > 0 ||
      bccParsed.invalid.length > 0
    ) {
      setValidationError("Please fix invalid email address(es) before sending.");
      return;
    }
    if (totalUniqueRecipients === 0) {
      setValidationError(
        "Please enter at least one valid recipient in To, CC, or BCC, or upload a CSV/Excel sheet."
      );
      return;
    }
    if (!subject.trim()) {
      setValidationError("Please enter an email subject.");
      return;
    }
    if (!body.trim()) {
      setValidationError("Please write an email message before sending.");
      return;
    }
    if (scheduledAtInput) {
      const parsed = new Date(scheduledAtInput);
      if (Number.isNaN(parsed.getTime()) || parsed.getTime() <= Date.now() - 60_000) {
        setValidationError("Scheduled send time must be a valid future date and time.");
        return;
      }
    }

    setConfirmOpen(true);
  };

  const handleSaveDraft = async () => {
    setValidationError(null);
    setDraftNotice(null);
    if (
      toParsed.invalid.length > 0 ||
      ccParsed.invalid.length > 0 ||
      bccParsed.invalid.length > 0
    ) {
      setValidationError("Please fix invalid email address(es) before saving draft.");
      return;
    }

    setIsSavingDraft(true);
    try {
      const payload = {
        email_account_id: selectedAccountId || null,
        to: finalTo,
        cc: ccParsed.valid,
        bcc: finalBcc,
        subject: subject.trim(),
        body,
        body_type: bodyType,
        attachments: attachments.map((item) => item.document_id),
      };
      const res = draftId
        ? await updateEmailDraft(draftId, payload)
        : await createEmailDraft(payload);
      setDraftId(res.data.email_id);
      setDraftNotice(res.message);
    } catch (err) {
      setValidationError(
        err instanceof Error ? err.message : "Unable to save email draft."
      );
    } finally {
      setIsSavingDraft(false);
    }
  };

  const handleConfirmSend = async () => {
    if (!selectedAccountId) return;
    setDraftNotice(null);
    const shouldSendIndividually =
      totalUniqueRecipients > 1 && ccParsed.valid.length === 0 && sendIndividually;
    const payload = {
      email_account_id: selectedAccountId,
      to: finalTo,
      cc: ccParsed.valid,
      bcc: finalBcc,
      subject: subject.trim(),
      body,
      body_type: bodyType,
      attachments: attachments.map((item) => item.document_id),
      send_individually: shouldSendIndividually,
      idempotency_key: idempotencyKey,
      draft_id: draftId,
      scheduled_at: scheduledAtInput
        ? new Date(scheduledAtInput).toISOString()
        : null,
    };

    setConfirmOpen(false);
    const useBulkEndpoint =
      totalUniqueRecipients > 10 ||
      (Boolean(scheduledAtInput) && shouldSendIndividually);
    const started = useBulkEndpoint
      ? await submitBulkSend(payload)
      : await submitSend(payload);

    if (started) {
      setDraftId(undefined);
      setScheduledAtInput("");
      // Rotate idempotency key after confirmed send so future distinct emails succeed cleanly.
      setIdempotencyKey(generateIdempotencyKey());
    }
  };

  return (
    <div className="space-y-5">
      {aiDraftLoaded && (
        <Alert className="text-xs">
          <div className="flex items-center gap-2">
            <Sparkles className="h-3.5 w-3.5 text-[#6366F1]" />
            <span>
              AI-generated draft loaded into the composer. Review, select your
              recipients and sender account, and confirm before sending.
            </span>
          </div>
        </Alert>
      )}

      {validationError && <Alert variant="error">{validationError}</Alert>}
      {draftNotice && <Alert variant="success">{draftNotice}</Alert>}

      <SendingStatus
        isSending={isSending}
        isCheckingStatus={isCheckingStatus}
        error={sendError}
        result={sendResult}
        bulkJob={bulkJob}
        statusDetail={statusDetail}
        onRefreshStatus={(id) => void refreshStatus(id)}
        onCancelScheduled={(id) => void cancelScheduled(id)}
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Main Editor */}
        <div className="space-y-6 lg:col-span-8">
          <div className="border border-white/10 bg-[#0F0F11] p-4 space-y-5 sm:p-6">
            <h2 className="border-b border-white/[0.06] pb-3 text-base font-medium text-white">
              Sender &amp; Recipients
            </h2>

            <EmailAccountSelector
              accounts={accounts}
              selectedAccountId={selectedAccountId}
              isLoading={accountsLoading}
              loadError={accountsError}
              onSelect={(id) => {
                setSelectedAccountId(id);
                setValidationError(null);
              }}
            />

            <div className="space-y-4">
              <div className="flex flex-wrap items-end justify-between gap-2">
                <div className="w-full min-w-0 sm:min-w-[240px] sm:flex-1">
                  <RecipientInput
                    id="compose-recipients"
                    label="To"
                    value={toInput}
                    onChange={(val) => {
                      setToInput(val);
                      setValidationError(null);
                    }}
                    placeholder="@gmail.com"
                  />
                </div>
                <div className="flex flex-wrap items-center gap-2 pb-1">
                  {!showCc && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setShowCc(true)}
                    >
                      + CC
                    </Button>
                  )}
                  {!showBcc && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setShowBcc(true)}
                    >
                      + BCC
                    </Button>
                  )}
                  <input
                    ref={sheetInputRef}
                    type="file"
                    accept=".csv,.xlsx,.xls"
                    aria-label="Upload CSV or Excel recipient sheet"
                    className="hidden"
                    onChange={(e) => {
                      void handleSheetUpload(e.target.files?.[0]);
                      e.target.value = "";
                    }}
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={isUploadingSheet}
                    onClick={() => sheetInputRef.current?.click()}
                  >
                    <FileSpreadsheet className="h-4 w-4 text-[#6366F1]" />
                    {isUploadingSheet ? "Parsing..." : "Upload CSV / Excel"}
                  </Button>
                </div>
              </div>

              <SpreadsheetRecipientPicker
                extractResult={sheetExtractResult}
                selectedEmails={selectedSheetEmails}
                targetField={sheetTargetField}
                totalUniqueCount={totalUniqueRecipients}
                uploadError={sheetUploadError}
                onSelectedEmailsChange={setSelectedSheetEmails}
                onTargetFieldChange={setSheetTargetField}
                onExtractResultChange={setSheetExtractResult}
                onClearFile={() => {
                  setSheetExtractResult(null);
                  setSheetUploadError(null);
                  setSelectedSheetEmails([]);
                }}
              />

              {showCc && (
                <RecipientInput
                  id="compose-cc"
                  label="CC"
                  value={ccInput}
                  onChange={setCcInput}
                  placeholder="@gmail.com"
                />
              )}

              {showBcc && (
                <RecipientInput
                  id="compose-bcc"
                  label="BCC"
                  value={bccInput}
                  onChange={setBccInput}
                  placeholder="@gmail.com"
                />
              )}

              {totalUniqueRecipients > 1 && (
                <div className="border border-white/10 bg-[#0A0A0A] px-3.5 py-2.5">
                  {ccParsed.valid.length > 0 ? (
                    <p className="text-xs text-[#A1A1AA]">
                      Group email mode is active because CC recipients are included.
                    </p>
                  ) : (
                    <div className="flex items-start justify-between gap-3">
                      <div className="text-xs text-[#E4E4E7]">
                        <span className="font-medium text-white">
                          Send separately to each recipient (1-to-1)
                        </span>
                        <span className="mt-0.5 block text-[11px] text-[#A1A1AA]">
                          Dispatches an individual email per address for better inbox delivery and privacy.
                        </span>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={sendIndividually}
                        aria-label="Send separately to each recipient"
                        onClick={() => setSendIndividually((prev) => !prev)}
                        className={`mt-0.5 inline-flex h-5 w-9 shrink-0 items-center border transition-colors ${
                          sendIndividually
                            ? "border-[#6366F1] bg-[#6366F1] justify-end"
                            : "border-white/20 bg-[#0F0F11] justify-start"
                        }`}
                      >
                        <span className="mx-0.5 h-3.5 w-3.5 bg-white" />
                      </button>
                    </div>
                  )}
                </div>
              )}

              {findUnfilledPlaceholders(subject, body).length > 0 && (
                <Alert variant="info" className="text-xs">
                  Unfilled placeholders detected ({findUnfilledPlaceholders(subject, body).join(", ")}). Replace bracketed text before sending so spam filters don&apos;t flag your email.
                </Alert>
              )}
            </div>

            <div className="space-y-2">
              <Label htmlFor="compose-subject">Subject</Label>
              <Input
                id="compose-subject"
                value={subject}
                onChange={(e) => {
                  setSubject(e.target.value);
                  setValidationError(null);
                }}
                placeholder="Enter email subject..."
              />
            </div>
          </div>

          <div className="border border-white/10 bg-[#0F0F11] p-4 space-y-4 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] pb-3">
              <Label htmlFor="compose-body" className="text-base font-medium text-white">
                Message
              </Label>
              <div className="flex flex-wrap items-center gap-2">
                {bodyType === "html" && (
                  <div className="flex items-center gap-1 border border-white/10 bg-[#0A0A0A] p-0.5">
                    <button
                      type="button"
                      onClick={() => setMessageView("write")}
                      className={`flex items-center gap-1 px-2.5 py-1 text-xs font-medium ${
                        messageView === "write"
                          ? "bg-[#6366F1] text-white"
                          : "text-[#D4D4D8] hover:text-white"
                      }`}
                    >
                      <Code2 className="h-3.5 w-3.5" />
                      Write
                    </button>
                    <button
                      type="button"
                      onClick={() => setMessageView("preview")}
                      className={`flex items-center gap-1 px-2.5 py-1 text-xs font-medium ${
                        messageView === "preview"
                          ? "bg-[#6366F1] text-white"
                          : "text-[#D4D4D8] hover:text-white"
                      }`}
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Preview
                    </button>
                  </div>
                )}

                <select
                  aria-label="Message format"
                  value={bodyType}
                  onChange={(e) => {
                    const next = e.target.value as EmailBodyType;
                    setBodyType(next);
                    if (next === "text") setMessageView("write");
                  }}
                  className="h-9 border border-white/15 bg-[#0A0A0A] px-3 text-sm font-normal text-white focus:border-[#6366F1] focus:outline-none"
                >
                  <option value="text">Plain Text</option>
                  <option value="html">HTML (Optional)</option>
                </select>
              </div>
            </div>

            {bodyType === "html" && messageView === "preview" ? (
              <iframe
                title="Compose HTML Preview"
                sandbox=""
                srcDoc={`<!DOCTYPE html><html><head><meta charset="utf-8" /><style>body{margin:0;padding:16px;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;font-size:14px;line-height:1.6;color:${theme === "light" ? "#0f172a" : "#e4e4e7"};background:${theme === "light" ? "#ffffff" : "#0a0a0a"};word-break:break-word;}p{margin:0 0 12px 0;}</style></head><body>${body || "<p>Nothing to preview yet.</p>"}</body></html>`}
                className="h-72 w-full border border-white/15 bg-[#0A0A0A]"
              />
            ) : (
              <textarea
                id="compose-body"
                rows={11}
                value={body}
                onChange={(e) => {
                  setBody(e.target.value);
                  setValidationError(null);
                }}
                placeholder={
                  bodyType === "html"
                    ? "Write your HTML email message..."
                    : "Write your message..."
                }
                className="w-full border border-white/15 bg-[#0A0A0A] px-3.5 py-3 text-sm font-normal leading-relaxed text-white placeholder:text-white/30 focus:border-[#6366F1] focus:outline-none"
              />
            )}
          </div>
        </div>

        {/* Right Sidebar: Attachments & Delivery */}
        <div className="space-y-6 lg:col-span-4">
          <div className="border border-white/10 bg-[#0F0F11] p-4 sm:p-6">
            <AttachmentPicker
              attachments={attachments}
              provider={selectedAccount?.provider}
              onChange={setAttachments}
            />
          </div>

          <div className="border border-white/10 bg-[#0F0F11] p-4 space-y-5 sm:p-6">
            <h2 className="border-b border-white/[0.06] pb-3 text-base font-medium text-white">
              Delivery &amp; Actions
            </h2>

            <div className="space-y-2">
              <Label htmlFor="compose-schedule-time">
                Schedule Send Time (Optional)
              </Label>
              <p className="text-sm font-normal text-[#A1A1AA]">
                Leave empty to send immediately, or pick a future time.
              </p>
              <div className="flex items-center gap-2">
                <Input
                  id="compose-schedule-time"
                  type="datetime-local"
                  value={scheduledAtInput}
                  onChange={(e) => {
                    setScheduledAtInput(e.target.value);
                    setValidationError(null);
                  }}
                  className="w-full"
                />
                {scheduledAtInput && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setScheduledAtInput("")}
                  >
                    Clear
                  </Button>
                )}
              </div>
            </div>

            <div className="border-t border-white/10 pt-4 space-y-3">
              <p className="text-sm font-normal text-[#A1A1AA]">
                {totalUniqueRecipients > 0
                  ? `Ready for ${totalUniqueRecipients} recipient${totalUniqueRecipients === 1 ? "" : "s"}`
                  : "Add recipients and select a connected account to send."}
              </p>

              <Button
                type="button"
                variant="primary"
                disabled={isSending || accountsLoading}
                onClick={handleOpenConfirm}
                className="w-full justify-center"
              >
                <Send className="h-4 w-4" />
                {isSending
                  ? "Sending..."
                  : scheduledAtInput
                    ? "Schedule Email"
                    : "Send Email"}
              </Button>

              <Button
                type="button"
                variant="outline"
                disabled={isSending || isSavingDraft}
                onClick={() => void handleSaveDraft()}
                className="w-full justify-center"
              >
                <Save className="h-4 w-4" />
                {isSavingDraft ? "Saving..." : draftId ? "Update Draft" : "Save Draft"}
              </Button>
            </div>
          </div>
        </div>
      </div>

      <SendConfirmationDialog
        isOpen={confirmOpen}
        isSending={isSending}
        senderAccount={selectedAccount}
        recipientCount={totalUniqueRecipients}
        sendIndividually={
          totalUniqueRecipients > 1 && ccParsed.valid.length === 0 && sendIndividually
        }
        subject={subject.trim()}
        attachmentCount={attachments.length}
        scheduledAt={scheduledAtInput || undefined}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => void handleConfirmSend()}
      />
    </div>
  );
}
