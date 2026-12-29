import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  Check,
  Code2,
  Copy,
  Eye,
  FileText,
  Languages,
  MessageSquarePlus,
  Send,
  Sparkles,
  Wand2,
  X,
} from "lucide-react";

import { AssistantRecipientPicker } from "@/components/assistant/AssistantRecipientPicker";
import { AttachmentPicker } from "@/components/email/AttachmentPicker";
import { EmailAccountSelector } from "@/components/email/EmailAccountSelector";
import { parseRecipientInput } from "@/components/email/RecipientInput";
import { SendingStatus } from "@/components/email/SendingStatus";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAiAssistant } from "@/contexts/AiAssistantContext";
import { useTheme } from "@/contexts/ThemeContext";
import { useEmailSending } from "@/hooks/useEmailSending";
import {
  convertAiEmailLanguage,
  convertAiEmailTone,
  generateAiEmailStream,
  rewriteAiEmail,
} from "@/services/aiAssistant.service";
import { listEmailAccounts } from "@/services/emailAccount.service";
import { findUnfilledPlaceholders } from "@/utils/validation";
import type {
  AiEmailDraftData,
  AiEmailTone,
  AiSupportedLanguage,
} from "@/types/aiAssistant.types";
import type { ValidatedAttachmentItem } from "@/types/document";
import type { EmailBodyType } from "@/types/email.types";
import type { EmailAccount } from "@/types/emailAccount";

const AI_DRAFT_STORAGE_KEY = "smartmail_ai_draft";

const TONE_OPTIONS: { value: AiEmailTone; label: string }[] = [
  { value: "professional", label: "Professional" },
  { value: "formal", label: "Formal" },
  { value: "friendly", label: "Friendly" },
  { value: "polite", label: "Polite" },
  { value: "persuasive", label: "Persuasive" },
  { value: "confident", label: "Confident" },
  { value: "apologetic", label: "Apologetic" },
  { value: "casual", label: "Casual" },
];

const LANGUAGE_OPTIONS: AiSupportedLanguage[] = [
  "English",
  "Hindi",
  "Hinglish",
  "Spanish",
  "French",
  "German",
];

const QUICK_PROMPT_SUGGESTIONS: Array<{ label: string; prompt: string }> = [
  {
    label: "Follow-up after demo",
    prompt:
      "Write a professional follow-up email after a product demo thanking the client and proposing a 15-minute call next Tuesday.",
  },
  {
    label: "Customer onboarding welcome",
    prompt:
      "Write a formal onboarding welcome email to a new enterprise customer with next steps.",
  },
  {
    label: "Leave request email",
    prompt:
      "Write a polite leave request email to my manager for 2 days next week.",
  },
];

function generateIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `ai-send-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function buildSafeHtmlPreviewDocument(
  htmlBody: string,
  theme: "dark" | "light"
): string {
  const isLight = theme === "light";
  return `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {
    margin: 0;
    padding: 16px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 14px;
    line-height: 1.6;
    color: ${isLight ? "#0f172a" : "#e4e4e7"};
    background: ${isLight ? "#ffffff" : "#0a0a0a"};
    word-break: break-word;
  }
  a { color: ${isLight ? "#4338ca" : "#818cf8"}; }
  p { margin: 0 0 12px 0; }
  ul, ol { margin: 0 0 12px 0; padding-left: 20px; }
</style>
</head>
<body>${htmlBody}</body>
</html>`;
}

export function AiAssistantDrawer() {
  const navigate = useNavigate();
  const location = useLocation();
  const { theme } = useTheme();
  const { drawerOpen, closeDrawer, applyDraftToCompose } = useAiAssistant();
  const sendPanelRef = useRef<HTMLDivElement | null>(null);

  const [inputMode, setInputMode] = useState<"prompt" | "structured">("prompt");
  const [promptText, setPromptText] = useState("");
  const [emailPurpose, setEmailPurpose] = useState("");
  const [recipientHint, setRecipientHint] = useState("");
  const [keyPointsText, setKeyPointsText] = useState("");
  const [additionalInstructions, setAdditionalInstructions] = useState("");
  const [bodyFormat, setBodyFormat] = useState<EmailBodyType>("text");
  const [tone, setTone] = useState<AiEmailTone>("professional");
  const [language, setLanguage] = useState<AiSupportedLanguage>("English");

  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(null);
  const [generatedDraft, setGeneratedDraft] = useState<AiEmailDraftData | null>(
    null
  );
  const [draftSubject, setDraftSubject] = useState("");
  const [draftBody, setDraftBody] = useState("");
  const [draftBodyType, setDraftBodyType] = useState<EmailBodyType>("text");
  const [outputViewMode, setOutputViewMode] = useState<"preview" | "source">(
    "source"
  );

  const [rewriteInstruction, setRewriteInstruction] = useState("");
  const [targetTone, setTargetTone] = useState<AiEmailTone>("friendly");
  const [targetLanguage, setTargetLanguage] =
    useState<AiSupportedLanguage>("Hinglish");

  const [isGenerating, setIsGenerating] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [aiNotice, setAiNotice] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // Direct send panel inside drawer
  const [sendPanelOpen, setSendPanelOpen] = useState(false);
  const [sendSubject, setSendSubject] = useState("");
  const [sendBody, setSendBody] = useState("");
  const [sendBodyType, setSendBodyType] = useState<EmailBodyType>("text");
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [accountsLoading, setAccountsLoading] = useState(false);
  const [accountsError, setAccountsError] = useState<string | null>(null);
  const [selectedAccountId, setSelectedAccountId] = useState("");
  const [manualTo, setManualTo] = useState("");
  const [manualCc, setManualCc] = useState("");
  const [manualBcc, setManualBcc] = useState("");
  const [selectedFileEmails, setSelectedFileEmails] = useState<string[]>([]);
  const [fileTargetField, setFileTargetField] = useState<"to" | "bcc">("to");
  const [sendIndividually, setSendIndividually] = useState(true);
  const [attachments, setAttachments] = useState<ValidatedAttachmentItem[]>([]);
  const [sendValidationError, setSendValidationError] = useState<string | null>(
    null
  );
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
    if (!drawerOpen || accounts.length > 0) return;
    let active = true;
    async function loadAccounts() {
      setAccountsLoading(true);
      setAccountsError(null);
      try {
        const res = await listEmailAccounts();
        if (!active) return;
        const items = res.data || [];
        setAccounts(items);
        const preferred =
          items.find(
            (acc) => acc.is_default && acc.account_status === "connected"
          ) ??
          items.find((acc) => acc.account_status === "connected") ??
          items.find((acc) => acc.account_status !== "disconnected");
        if (preferred) {
          setSelectedAccountId(preferred.id);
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
  }, [drawerOpen, accounts.length]);

  const selectedAccount = useMemo(
    () => accounts.find((acc) => acc.id === selectedAccountId),
    [accounts, selectedAccountId]
  );

  const unfilledPlaceholders = useMemo(
    () => (sendPanelOpen ? findUnfilledPlaceholders(sendSubject, sendBody) : []),
    [sendPanelOpen, sendSubject, sendBody]
  );

  if (!drawerOpen) return null;

  const applyGeneratedDraft = (draft: AiEmailDraftData, notice?: string) => {
    setGeneratedDraft(draft);
    setDraftSubject(draft.subject);
    setDraftBody(draft.body);
    setDraftBodyType(draft.body_type);
    setSendSubject(draft.subject);
    setSendBody(draft.body);
    setSendBodyType(draft.body_type);
    setOutputViewMode(draft.body_type === "html" ? "preview" : "source");
    if (draft.conversation_id) {
      setActiveConversationId(draft.conversation_id);
    }
    if (notice) {
      setAiNotice(notice);
    }
    resetFeedback();
    setIdempotencyKey(generateIdempotencyKey());
  };

  const handleGenerate = async () => {
    setAiError(null);
    setAiNotice(null);
    setIsGenerating(true);
    setIsStreaming(true);

    // Prepare live output container immediately so streamed tokens appear one by one.
    setGeneratedDraft({
      subject: "",
      body: "",
      body_type: bodyFormat,
      tone,
      language,
      model: "streaming",
      conversation_id: activeConversationId,
    });
    setDraftSubject("");
    setDraftBody("");
    setDraftBodyType(bodyFormat);
    setSendSubject("");
    setSendBody("");
    setSendBodyType(bodyFormat);
    setOutputViewMode("source");

    let hasReceivedDelta = false;
    try {
      const payload =
        inputMode === "prompt"
          ? {
              prompt: promptText.trim(),
              tone,
              language,
              body_format: bodyFormat,
              additional_instructions:
                additionalInstructions.trim() || undefined,
              conversation_id: activeConversationId,
            }
          : {
              email_purpose: emailPurpose.trim(),
              recipient: recipientHint.trim() || undefined,
              key_points: keyPointsText
                .split("\n")
                .map((s) => s.trim())
                .filter(Boolean),
              tone,
              language,
              body_format: bodyFormat,
              additional_instructions:
                additionalInstructions.trim() || undefined,
              conversation_id: activeConversationId,
            };

      const res = await generateAiEmailStream(payload, {
        onDelta: ({ subject, body }) => {
          hasReceivedDelta = true;
          if (subject) {
            setDraftSubject(subject);
            setSendSubject(subject);
          }
          if (body) {
            setDraftBody(body);
            setSendBody(body);
          }
        },
      });
      applyGeneratedDraft(res.data, res.message);
    } catch (err) {
      setAiError(
        err instanceof Error
          ? err.message
          : "Unable to generate email. Verify Gemini configuration."
      );
      if (!hasReceivedDelta) {
        setGeneratedDraft(null);
      }
    } finally {
      setIsStreaming(false);
      setIsGenerating(false);
    }
  };

  const handleRewrite = async () => {
    if (!draftBody.trim() || !rewriteInstruction.trim()) return;
    setAiError(null);
    setAiNotice(null);
    setIsGenerating(true);
    try {
      const res = await rewriteAiEmail({
        existing_email: draftBody,
        improvement_instruction: rewriteInstruction.trim(),
        tone,
        language,
        subject: draftSubject.trim() || undefined,
        body_format: draftBodyType,
        conversation_id: activeConversationId,
      });
      applyGeneratedDraft(res.data, res.message);
      setRewriteInstruction("");
    } catch (err) {
      setAiError(
        err instanceof Error ? err.message : "Unable to rewrite email."
      );
    } finally {
      setIsGenerating(false);
    }
  };

  const handleConvertTone = async () => {
    if (!draftBody.trim()) return;
    setAiError(null);
    setAiNotice(null);
    setIsGenerating(true);
    try {
      const res = await convertAiEmailTone({
        existing_email: draftBody,
        target_tone: targetTone,
        subject: draftSubject.trim() || undefined,
        body_format: draftBodyType,
        conversation_id: activeConversationId,
      });
      setTone(targetTone);
      applyGeneratedDraft(res.data, res.message);
    } catch (err) {
      setAiError(
        err instanceof Error ? err.message : "Unable to convert email tone."
      );
    } finally {
      setIsGenerating(false);
    }
  };

  const handleConvertLanguage = async () => {
    if (!draftBody.trim()) return;
    setAiError(null);
    setAiNotice(null);
    setIsGenerating(true);
    try {
      const res = await convertAiEmailLanguage({
        existing_email: draftBody,
        target_language: targetLanguage,
        subject: draftSubject.trim() || undefined,
        body_format: draftBodyType,
        conversation_id: activeConversationId,
      });
      setLanguage(targetLanguage);
      applyGeneratedDraft(res.data, res.message);
    } catch (err) {
      setAiError(
        err instanceof Error ? err.message : "Unable to translate email."
      );
    } finally {
      setIsGenerating(false);
    }
  };

  const handleNewDraft = () => {
    setActiveConversationId(null);
    setGeneratedDraft(null);
    setDraftSubject("");
    setDraftBody("");
    setAttachments([]);
    setSendPanelOpen(false);
    setSendValidationError(null);
    setAiError(null);
    setAiNotice(null);
    resetFeedback();
  };

  const handleClickSendButton = () => {
    setSendSubject(draftSubject);
    setSendBody(draftBody);
    setSendBodyType(draftBodyType);
    setSendValidationError(null);
    setSendPanelOpen(true);
    window.setTimeout(() => {
      sendPanelRef.current?.scrollIntoView?.({
        behavior: "smooth",
        block: "start",
      });
    }, 50);
  };

  const handleUseInCompose = () => {
    const aiDraft = {
      subject: draftSubject,
      body: draftBody,
      body_type: draftBodyType,
      attachments: attachments.length > 0 ? attachments : undefined,
    };
    try {
      window.sessionStorage.setItem(
        AI_DRAFT_STORAGE_KEY,
        JSON.stringify(aiDraft)
      );
    } catch {
      // Non-fatal if sessionStorage is unavailable.
    }
    applyDraftToCompose(aiDraft);
    closeDrawer();
    if (!location.pathname.startsWith("/compose")) {
      navigate("/compose", { state: { aiDraft } });
    }
  };

  const handleCopyEmail = async () => {
    try {
      await navigator.clipboard.writeText(
        `Subject: ${draftSubject}\n\n${draftBody}`
      );
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard fallback ignored.
    }
  };

  const handleDispatchEmail = async () => {
    setSendValidationError(null);
    resetFeedback();

    if (!selectedAccountId || !selectedAccount) {
      setSendValidationError(
        "Please connect and select an active sender email account before sending."
      );
      return;
    }
    if (selectedAccount.account_status === "reconnect_required") {
      setSendValidationError(
        "The selected email account requires reauthorization in Settings."
      );
      return;
    }

    const toParsed = parseRecipientInput(manualTo);
    const ccParsed = parseRecipientInput(manualCc);
    const bccParsed = parseRecipientInput(manualBcc);

    if (
      toParsed.invalid.length > 0 ||
      ccParsed.invalid.length > 0 ||
      bccParsed.invalid.length > 0
    ) {
      setSendValidationError(
        "Please fix invalid email address(es) before sending."
      );
      return;
    }

    const finalTo =
      fileTargetField === "to"
        ? Array.from(new Set([...toParsed.valid, ...selectedFileEmails]))
        : toParsed.valid;
    const finalBcc =
      fileTargetField === "bcc"
        ? Array.from(new Set([...bccParsed.valid, ...selectedFileEmails]))
        : bccParsed.valid;
    const totalUnique = new Set([...finalTo, ...ccParsed.valid, ...finalBcc])
      .size;

    if (totalUnique === 0) {
      setSendValidationError(
        "Please type at least one recipient email or select emails from an uploaded CSV/Excel file."
      );
      return;
    }
    if (!sendSubject.trim()) {
      setSendValidationError("Email subject cannot be empty.");
      return;
    }
    if (!sendBody.trim()) {
      setSendValidationError("Email message output cannot be empty.");
      return;
    }

    const shouldSendIndividually =
      totalUnique > 1 && ccParsed.valid.length === 0 && sendIndividually;

    const payload = {
      email_account_id: selectedAccountId,
      to: finalTo,
      cc: ccParsed.valid,
      bcc: finalBcc,
      subject: sendSubject.trim(),
      body: sendBody,
      body_type: sendBodyType,
      attachments: attachments.map((item) => item.document_id),
      send_individually: shouldSendIndividually,
      idempotency_key: idempotencyKey,
    };

    const started =
      totalUnique > 10
        ? await submitBulkSend(payload)
        : await submitSend(payload);

    if (started) {
      setIdempotencyKey(generateIdempotencyKey());
    }
  };

  const canGenerate =
    inputMode === "prompt"
      ? Boolean(promptText.trim())
      : Boolean(emailPurpose.trim());

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="AI Email Assistant"
      className="fixed inset-0 z-50 flex flex-col bg-[#0F0F11]"
    >
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-[#0F0F11] px-4 py-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center border border-[#6366F1]/50 bg-[#6366F1]/15">
            <Sparkles className="h-4 w-4 text-[#6366F1]" />
          </span>
          <div>
            <h2 className="text-lg font-semibold text-white">
              AI Email Assistant
            </h2>
            <p className="text-sm font-normal text-[#A1A1AA]">
              Generate HTML or plain-text emails, attach documents, and send directly or insert into Compose.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleNewDraft}
          >
            <MessageSquarePlus className="h-4 w-4" />
            New Draft
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Close AI Email Assistant"
            onClick={closeDrawer}
          >
            <X className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
        <div className="w-full space-y-6">
          <div
            className={
              generatedDraft
                ? "grid grid-cols-1 gap-6 xl:grid-cols-12"
                : "w-full"
            }
          >
            {/* Generation Controls */}
            <div
              className={`border border-white/10 bg-[#0A0A0A] p-4 space-y-4 sm:p-5 ${
                generatedDraft ? "xl:col-span-5" : "w-full"
              }`}
            >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-white">
              Generate Email Draft
            </span>
            <div className="flex items-center gap-1 border border-white/10 bg-[#0F0F11] p-0.5">
              <button
                type="button"
                onClick={() => setInputMode("prompt")}
                className={`px-3 py-1 text-sm font-medium transition-colors ${
                  inputMode === "prompt"
                    ? "bg-[#6366F1] text-white"
                    : "text-[#D4D4D8] hover:text-white"
                }`}
              >
                Quick Prompt
              </button>
              <button
                type="button"
                onClick={() => setInputMode("structured")}
                className={`px-3 py-1 text-sm font-medium transition-colors ${
                  inputMode === "structured"
                    ? "bg-[#6366F1] text-white"
                    : "text-[#D4D4D8] hover:text-white"
                }`}
              >
                Structured Brief
              </button>
            </div>
          </div>

          {aiError && <Alert variant="error">{aiError}</Alert>}
          {aiNotice && <Alert variant="success">{aiNotice}</Alert>}

          {inputMode === "prompt" ? (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor="ai-email-prompt">
                  What email should the assistant write?
                </Label>
                <span className="text-xs text-[#A1A1AA]">
                  {promptText.length.toLocaleString()} / 15,000
                </span>
              </div>
              <textarea
                id="ai-email-prompt"
                rows={5}
                maxLength={15000}
                value={promptText}
                onChange={(e) => setPromptText(e.target.value)}
                placeholder="Describe the email you want to generate..."
                className="min-h-[120px] max-h-[260px] w-full resize-y border border-white/15 bg-[#0F0F11] p-3.5 text-sm font-normal text-white placeholder:text-white/30 focus:border-[#6366F1] focus:outline-none"
              />
              <div className="flex flex-wrap gap-2">
                {QUICK_PROMPT_SUGGESTIONS.map((item) => (
                  <button
                    key={item.label}
                    type="button"
                    onClick={() => setPromptText(item.prompt)}
                    className="border border-white/15 bg-[#0F0F11] px-3 py-1.5 text-sm font-normal text-[#D4D4D8] hover:border-[#6366F1] hover:text-white"
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="ai-structured-purpose">Email Purpose *</Label>
                <Input
                  id="ai-structured-purpose"
                  value={emailPurpose}
                  onChange={(e) => setEmailPurpose(e.target.value)}
                  placeholder="Follow up on proposal..."
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="ai-structured-recipient">
                  Intended Recipient
                </Label>
                <Input
                  id="ai-structured-recipient"
                  value={recipientHint}
                  onChange={(e) => setRecipientHint(e.target.value)}
                  placeholder="Name or role..."
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="ai-structured-extra">
                  Additional Instructions
                </Label>
                <Input
                  id="ai-structured-extra"
                  value={additionalInstructions}
                  onChange={(e) => setAdditionalInstructions(e.target.value)}
                  placeholder="Keep concise with bullet points..."
                />
              </div>
              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="ai-structured-points">
                  Key Points (one per line)
                </Label>
                <textarea
                  id="ai-structured-points"
                  rows={3}
                  value={keyPointsText}
                  onChange={(e) => setKeyPointsText(e.target.value)}
                  placeholder={"Summarize pricing tiers\nOffer 15-minute call"}
                  className="w-full border border-white/15 bg-[#0F0F11] p-3 text-sm font-normal text-white placeholder:text-white/30 focus:border-[#6366F1] focus:outline-none"
                />
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="space-y-1.5">
              <Label htmlFor="ai-output-format">Output Format</Label>
              <select
                id="ai-output-format"
                value={bodyFormat}
                onChange={(e) =>
                  setBodyFormat(e.target.value as EmailBodyType)
                }
                className="h-11 w-full border border-white/15 bg-[#0F0F11] px-3 text-sm font-normal text-white focus:border-[#6366F1] focus:outline-none"
              >
                <option value="text">Plain Text</option>
                <option value="html">HTML Format (Optional)</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="ai-tone-select">Tone</Label>
              <select
                id="ai-tone-select"
                value={tone}
                onChange={(e) => setTone(e.target.value as AiEmailTone)}
                className="h-11 w-full border border-white/15 bg-[#0F0F11] px-3 text-sm font-normal text-white focus:border-[#6366F1] focus:outline-none"
              >
                {TONE_OPTIONS.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="ai-language-select">Language</Label>
              <select
                id="ai-language-select"
                value={language}
                onChange={(e) =>
                  setLanguage(e.target.value as AiSupportedLanguage)
                }
                className="h-11 w-full border border-white/15 bg-[#0F0F11] px-3 text-sm font-normal text-white focus:border-[#6366F1] focus:outline-none"
              >
                {LANGUAGE_OPTIONS.map((lang) => (
                  <option key={lang} value={lang}>
                    {lang}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex justify-end pt-1">
            <Button
              type="button"
              disabled={!canGenerate || isGenerating}
              onClick={() => void handleGenerate()}
            >
              <Sparkles className="h-4 w-4" />
              {isGenerating ? "Generating Email..." : "Generate Email"}
            </Button>
          </div>
        </div>

        {/* Generated Email Output */}
        {generatedDraft && (
          <div className="border border-white/10 bg-[#0A0A0A] p-4 space-y-4 sm:p-5 xl:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-medium text-white">
                  Generated Output
                </h3>
                {isStreaming && (
                  <Badge variant="accent">Streaming...</Badge>
                )}
                <Badge variant="accent">{draftBodyType.toUpperCase()}</Badge>
                <Badge variant="neutral">{generatedDraft.tone}</Badge>
                <Badge variant="neutral">{generatedDraft.language}</Badge>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => void handleCopyEmail()}
                >
                  {copied ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-emerald-400" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      Copy
                    </>
                  )}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={handleUseInCompose}
                >
                  <FileText className="h-3.5 w-3.5" />
                  Use in Compose
                </Button>
                <Button
                  type="button"
                  size="sm"
                  onClick={handleClickSendButton}
                >
                  <Send className="h-3.5 w-3.5" />
                  Send
                </Button>
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ai-generated-subject">Generated Subject</Label>
              <Input
                id="ai-generated-subject"
                value={draftSubject}
                onChange={(e) => {
                  setDraftSubject(e.target.value);
                  setSendSubject(e.target.value);
                }}
              />
            </div>

            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label>Generated Message ({draftBodyType.toUpperCase()})</Label>
                <div className="flex items-center gap-1 border border-white/10 bg-[#0F0F11] p-0.5">
                  {draftBodyType === "html" && (
                    <button
                      type="button"
                      onClick={() => setOutputViewMode("preview")}
                      className={`flex items-center gap-1 px-2.5 py-1 text-xs ${
                        outputViewMode === "preview"
                          ? "bg-[#6366F1] text-white"
                          : "text-[#D4D4D8] hover:text-white"
                      }`}
                    >
                      <Eye className="h-3 w-3" />
                      HTML Preview
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setOutputViewMode("source")}
                    className={`flex items-center gap-1 px-2.5 py-1 text-xs ${
                      outputViewMode === "source" || draftBodyType === "text"
                        ? "bg-[#6366F1] text-white"
                        : "text-[#D4D4D8] hover:text-white"
                    }`}
                  >
                    <Code2 className="h-3 w-3" />
                    {draftBodyType === "html" ? "HTML Source / Edit" : "Edit Text"}
                  </button>
                </div>
              </div>

              {!isStreaming && draftBodyType === "html" && outputViewMode === "preview" ? (
                <iframe
                  title="Generated HTML Email Preview"
                  sandbox=""
                  srcDoc={buildSafeHtmlPreviewDocument(draftBody, theme)}
                  className="h-72 w-full border border-white/15 bg-[#0F0F11]"
                />
              ) : (
                <textarea
                  aria-label="Generated email message content"
                  rows={10}
                  readOnly={isStreaming}
                  value={draftBody}
                  onChange={(e) => {
                    setDraftBody(e.target.value);
                    setSendBody(e.target.value);
                  }}
                  placeholder={isStreaming ? "Streaming email content..." : ""}
                  className="w-full border border-white/15 bg-[#0F0F11] p-3 font-mono-light text-sm leading-relaxed text-white focus:border-[#6366F1] focus:outline-none"
                />
              )}
            </div>

            {/* Refinement Actions */}
            <div className="space-y-3 border-t border-white/10 pt-3">
              <div className="flex flex-col gap-2 sm:flex-row">
                <Input
                  aria-label="Rewrite instruction"
                  placeholder="Refine draft (e.g. Make shorter)..."
                  value={rewriteInstruction}
                  onChange={(e) => setRewriteInstruction(e.target.value)}
                />
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!rewriteInstruction.trim() || isGenerating}
                  onClick={() => void handleRewrite()}
                >
                  <Wand2 className="h-4 w-4" />
                  Rewrite
                </Button>
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div className="flex gap-1.5">
                  <select
                    aria-label="Target tone"
                    value={targetTone}
                    onChange={(e) =>
                      setTargetTone(e.target.value as AiEmailTone)
                    }
                    className="h-9 flex-1 border border-white/15 bg-[#0F0F11] px-2.5 text-sm text-white focus:border-[#6366F1] focus:outline-none"
                  >
                    {TONE_OPTIONS.map((item) => (
                      <option key={item.value} value={item.value}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={isGenerating}
                    onClick={() => void handleConvertTone()}
                  >
                    Tone
                  </Button>
                </div>

                <div className="flex gap-1.5">
                  <select
                    aria-label="Target language"
                    value={targetLanguage}
                    onChange={(e) =>
                      setTargetLanguage(e.target.value as AiSupportedLanguage)
                    }
                    className="h-9 flex-1 border border-white/15 bg-[#0F0F11] px-2.5 text-sm text-white focus:border-[#6366F1] focus:outline-none"
                  >
                    {LANGUAGE_OPTIONS.map((lang) => (
                      <option key={lang} value={lang}>
                        {lang}
                      </option>
                    ))}
                  </select>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={isGenerating}
                    onClick={() => void handleConvertLanguage()}
                  >
                    <Languages className="h-4 w-4" />
                    Translate
                  </Button>
                </div>
              </div>
            </div>
          </div>
        )}
          </div>

        {/* Direct Send Panel inside Full-Width Assistant */}
        {generatedDraft && sendPanelOpen && (
          <div
            ref={sendPanelRef}
            aria-label="Send Generated Email"
            className="border border-[#6366F1]/40 bg-[#0A0A0A] p-4 space-y-5 sm:p-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
              <h3 className="text-base font-medium text-white">
                Send Generated Email
              </h3>
              <Badge variant="ok">
                Subject &amp; {sendBodyType.toUpperCase()} Message Auto-Filled
              </Badge>
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="space-y-4 lg:col-span-7">
                <EmailAccountSelector
                  accounts={accounts}
                  selectedAccountId={selectedAccountId}
                  isLoading={accountsLoading}
                  loadError={accountsError}
                  onSelect={setSelectedAccountId}
                />

                <div className="space-y-1.5">
                  <Label htmlFor="ai-send-subject">
                    Subject (Auto-filled from AI Output)
                  </Label>
                  <Input
                    id="ai-send-subject"
                    value={sendSubject}
                    onChange={(e) => setSendSubject(e.target.value)}
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="ai-send-body">
                    Message Output to Send ({sendBodyType.toUpperCase()})
                  </Label>
                  <textarea
                    id="ai-send-body"
                    rows={8}
                    value={sendBody}
                    onChange={(e) => setSendBody(e.target.value)}
                    className="w-full border border-white/15 bg-[#0F0F11] p-3 font-mono-light text-sm leading-relaxed text-white focus:border-[#6366F1] focus:outline-none"
                  />
                </div>

                <AssistantRecipientPicker
                  manualTo={manualTo}
                  manualCc={manualCc}
                  manualBcc={manualBcc}
                  selectedFileEmails={selectedFileEmails}
                  fileTargetField={fileTargetField}
                  onManualToChange={setManualTo}
                  onManualCcChange={setManualCc}
                  onManualBccChange={setManualBcc}
                  onSelectedFileEmailsChange={setSelectedFileEmails}
                  onFileTargetFieldChange={setFileTargetField}
                  sendIndividually={sendIndividually}
                  onSendIndividuallyChange={setSendIndividually}
                  inputClassName="bg-[#0F0F11]"
                />
              </div>

              <div className="space-y-4 lg:col-span-5">
                <div className="border border-white/10 bg-[#0F0F11] p-4">
                  <AttachmentPicker
                    attachments={attachments}
                    provider={selectedAccount?.provider}
                    onChange={setAttachments}
                  />
                </div>

                {unfilledPlaceholders.length > 0 && (
                  <Alert variant="info" className="text-xs">
                    Unfilled placeholders detected ({unfilledPlaceholders.join(", ")}). Replace bracketed text before sending so spam filters don&apos;t flag your email.
                  </Alert>
                )}

                {sendValidationError && (
                  <Alert variant="error">{sendValidationError}</Alert>
                )}

                <SendingStatus
                  isSending={isSending}
                  isCheckingStatus={isCheckingStatus}
                  error={sendError}
                  result={sendResult}
                  bulkJob={bulkJob}
                  statusDetail={statusDetail}
                  onRefreshStatus={(emailId) => void refreshStatus(emailId)}
                  onCancelScheduled={(emailId) => void cancelScheduled(emailId)}
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-white/10 pt-3 sm:gap-3">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setSendPanelOpen(false)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                disabled={isSending}
                onClick={() => void handleDispatchEmail()}
              >
                <Send className="h-4 w-4" />
                {isSending ? "Sending Email..." : "Confirm & Send Email"}
              </Button>
            </div>
          </div>
        )}
        </div>
      </div>
    </div>
  );
}
