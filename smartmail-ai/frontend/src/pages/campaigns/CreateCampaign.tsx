import { useEffect, useState } from "react";
import { ArrowLeft, Save, Send, Sparkles } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { CampaignAIGeneratorModal } from "@/components/campaigns/CampaignAIGeneratorModal";
import { CampaignReviewDialog } from "@/components/campaigns/CampaignReviewDialog";
import { ColumnMapper } from "@/components/campaigns/ColumnMapper";
import { IndividualSendingPreview } from "@/components/campaigns/IndividualSendingPreview";
import { RecipientPreviewTable } from "@/components/campaigns/RecipientPreviewTable";
import { RecipientUploader } from "@/components/campaigns/RecipientUploader";
import { RecipientValidationSummary } from "@/components/campaigns/RecipientValidationSummary";
import { SendingModeSelector } from "@/components/campaigns/SendingModeSelector";
import { AttachmentPicker } from "@/components/email/AttachmentPicker";
import { EmailAccountSelector } from "@/components/email/EmailAccountSelector";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  confirmAndSendCampaign,
  createCampaign,
  getCampaign,
  importRecipientsIntoCampaign,
  updateCampaign,
  validateCampaign,
} from "@/services/campaign.service";
import { validateAttachments } from "@/services/document.service";
import { listEmailAccounts } from "@/services/emailAccount.service";
import type {
  CampaignItem,
  CampaignSendingMode,
  CampaignType,
  CampaignValidationSummary,
  SpreadsheetImportData,
} from "@/types/campaign.types";
import type { ValidatedAttachmentItem } from "@/types/document";
import type { EmailBodyType } from "@/types/email.types";
import type { EmailAccount } from "@/types/emailAccount";

export function CreateCampaign() {
  const { campaignId } = useParams<{ campaignId: string }>();
  const navigate = useNavigate();

  const [campaign, setCampaign] = useState<CampaignItem | null>(null);
  const [campaignName, setCampaignName] = useState("");
  const [senderAccountId, setSenderAccountId] = useState("");
  const [subjectTemplate, setSubjectTemplate] = useState("");
  const [bodyTemplate, setBodyTemplate] = useState("");
  const [bodyFormat, setBodyFormat] = useState<EmailBodyType>("text");
  const [campaignType, setCampaignType] = useState<CampaignType>("marketing");
  const [sendingMode, setSendingMode] = useState<CampaignSendingMode>("individual");
  const [unsubscribeEnabled, setUnsubscribeEnabled] = useState(true);
  const [batchSize, setBatchSize] = useState(20);
  const [ratePerMinute, setRatePerMinute] = useState(30);
  const [scheduledAt, setScheduledAt] = useState("");
  const [attachments, setAttachments] = useState<ValidatedAttachmentItem[]>([]);

  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [accountsLoading, setAccountsLoading] = useState(true);
  const [accountsError, setAccountsError] = useState<string | null>(null);

  const [importData, setImportData] = useState<SpreadsheetImportData | null>(null);
  const [validation, setValidation] = useState<CampaignValidationSummary | null>(null);
  const [isApplyingImport, setIsApplyingImport] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [aiModalOpen, setAiModalOpen] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [refreshCounter, setRefreshCounter] = useState(0);
  const [feedback, setFeedback] = useState<{ type: "ok" | "error"; text: string } | null>(null);

  useEffect(() => {
    setAccountsLoading(true);
    listEmailAccounts()
      .then((res) => {
        setAccounts(res.data);
        const def =
          res.data.find((a) => a.is_default && a.account_status === "connected") ??
          res.data.find((a) => a.account_status === "connected") ??
          res.data[0];
        if (def && !campaignId) {
          setSenderAccountId(def.id);
        }
      })
      .catch((err) => {
        setAccountsError(
          err instanceof Error ? err.message : "Failed to load email accounts."
        );
      })
      .finally(() => setAccountsLoading(false));
  }, [campaignId]);

  useEffect(() => {
    if (!campaignId) return;
    getCampaign(campaignId)
      .then((res) => {
        const c = res.data;
        setCampaign(c);
        setCampaignName(c.campaign_name);
        setSenderAccountId(c.sender_account_id ?? "");
        setSubjectTemplate(c.subject_template);
        setBodyTemplate(c.body_template);
        setBodyFormat(c.body_format);
        setCampaignType(c.campaign_type);
        setSendingMode(c.sending_mode ?? "individual");
        setUnsubscribeEnabled(c.unsubscribe_enabled);
        setBatchSize(c.batch_size);
        setRatePerMinute(c.rate_per_minute);
        if (c.scheduled_at) {
          const d = new Date(c.scheduled_at);
          if (!Number.isNaN(d.getTime())) {
            const pad = (n: number) => String(n).padStart(2, "0");
            setScheduledAt(
              `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
            );
          }
        }
        if (c.attachment_ids.length > 0) {
          void validateAttachments(c.attachment_ids)
            .then((attRes) => setAttachments(attRes.attachments))
            .catch(() => {});
        }
        return validateCampaign(c.id).then((v) => setValidation(v.data));
      })
      .catch((err) => {
        setFeedback({
          type: "error",
          text: err instanceof Error ? err.message : "Failed to load campaign.",
        });
      });
  }, [campaignId]);

  const selectedAccount = accounts.find((a) => a.id === senderAccountId);
  const placeholders =
    importData?.available_placeholders ??
    campaign?.available_placeholders ??
    ["name", "email", "company", "designation"];

  const ensureSavedDraft = async (): Promise<CampaignItem> => {
    const payload = {
      campaign_name: campaignName.trim() || "Untitled Bulk Campaign",
      sender_account_id: senderAccountId || null,
      subject_template: subjectTemplate,
      body_template: bodyTemplate,
      body_format: bodyFormat,
      attachment_ids: attachments.map((a) => a.document_id),
      campaign_type: campaignType,
      sending_mode: sendingMode,
      unsubscribe_enabled: unsubscribeEnabled,
      batch_size: batchSize,
      rate_per_minute: ratePerMinute,
      scheduled_at: scheduledAt ? new Date(scheduledAt).toISOString() : null,
    };
    if (campaign) {
      const res = await updateCampaign(campaign.id, payload);
      setCampaign(res.data);
      return res.data;
    }
    const res = await createCampaign(payload);
    setCampaign(res.data);
    return res.data;
  };

  const handleSaveDraft = async () => {
    setFeedback(null);
    setIsSaving(true);
    try {
      const saved = await ensureSavedDraft();
      const v = await validateCampaign(saved.id);
      setValidation(v.data);
      setRefreshCounter((n) => n + 1);
      setFeedback({ type: "ok", text: "Campaign draft saved." });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to save draft.",
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleApplyImport = async (mapping: {
    emailColumn: string;
    nameColumn: string;
    companyColumn: string;
    designationColumn: string;
    excludeDuplicates: boolean;
  }) => {
    if (!importData) return;
    setFeedback(null);
    setIsApplyingImport(true);
    try {
      const saved = await ensureSavedDraft();
      const res = await importRecipientsIntoCampaign(saved.id, {
        import_id: importData.import_id,
        selected_sheets: importData.selected_sheets,
        email_column: mapping.emailColumn,
        name_column: mapping.nameColumn || null,
        company_column: mapping.companyColumn || null,
        designation_column: mapping.designationColumn || null,
        exclude_duplicates: mapping.excludeDuplicates,
        replace_existing: true,
      });
      setCampaign(res.data.campaign);
      setValidation(res.data.validation);
      setRefreshCounter((n) => n + 1);
      setFeedback({
        type: "ok",
        text: `Imported ${res.data.validation.valid_emails} valid recipient(s).`,
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Recipient import failed.",
      });
    } finally {
      setIsApplyingImport(false);
    }
  };

  const handleOpenReview = async () => {
    setFeedback(null);
    setReviewError(null);
    try {
      const saved = await ensureSavedDraft();
      const v = await validateCampaign(saved.id);
      setValidation(v.data);
      setReviewOpen(true);
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to validate campaign.",
      });
    }
  };

  const handleConfirmSend = async () => {
    if (!campaign) return;
    setReviewError(null);
    if (scheduledAt) {
      const parsed = new Date(scheduledAt);
      if (Number.isNaN(parsed.getTime()) || parsed.getTime() <= Date.now() - 60_000) {
        setReviewError("Scheduled send time must be a valid future date and time.");
        return;
      }
    }
    setIsSending(true);
    try {
      const res = await confirmAndSendCampaign(campaign.id, {
        confirmed: true,
        permission_confirmed: true,
        scheduled_at: scheduledAt ? new Date(scheduledAt).toISOString() : null,
      });
      setReviewOpen(false);
      navigate(`/campaigns/${res.data.id}`);
    } catch (err) {
      setReviewError(
        err instanceof Error ? err.message : "Failed to start campaign."
      );
    } finally {
      setIsSending(false);
    }
  };

  const insertPlaceholder = (key: string) => {
    setBodyTemplate((prev) => `${prev}{{${key}}}`);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border border-white/10 bg-[#0F0F11] p-6">
        <div>
          <Link
            to="/campaigns"
            className="inline-flex items-center gap-1.5 font-mono-light text-[11px] uppercase tracking-wider text-[#A1A1AA] hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Campaigns
          </Link>
          <h1 className="mt-2 text-2xl font-light tracking-tight text-white">
            {campaign ? `Edit Campaign: ${campaign.campaign_name}` : "Create Bulk Email Campaign"}
          </h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isSaving}
            onClick={() => void handleSaveDraft()}
          >
            <Save className="h-3.5 w-3.5" />
            {isSaving ? "Saving..." : "Save Draft"}
          </Button>
          <Button
            type="button"
            size="sm"
            onClick={() => void handleOpenReview()}
          >
            <Send className="h-3.5 w-3.5" />
            Review & Send Campaign
          </Button>
        </div>
      </div>

      {feedback && (
        <Alert variant={feedback.type === "error" ? "error" : "info"} className="text-xs">
          {feedback.text}
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="border border-white/10 bg-[#0F0F11] p-6 space-y-4">
          <h2 className="text-sm font-normal text-white">
            1. Campaign Details & Sender Account
          </h2>
          <div className="space-y-1.5">
            <Label htmlFor="camp-name">Campaign Name *</Label>
            <Input
              id="camp-name"
              placeholder="e.g. Q1 Product Outreach"
              value={campaignName}
              onChange={(e) => setCampaignName(e.target.value)}
            />
          </div>

          <EmailAccountSelector
            accounts={accounts}
            selectedAccountId={senderAccountId}
            isLoading={accountsLoading}
            loadError={accountsError}
            onSelect={setSenderAccountId}
          />

          <SendingModeSelector
            value={sendingMode}
            onChange={setSendingMode}
          />

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label htmlFor="camp-type">Campaign Type</Label>
              <select
                id="camp-type"
                value={campaignType}
                onChange={(e) => setCampaignType(e.target.value as CampaignType)}
                className="h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-xs font-light text-white"
              >
                <option value="marketing">Marketing / Outreach</option>
                <option value="transactional">Transactional Notice</option>
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="camp-format">Email Format</Label>
              <select
                id="camp-format"
                value={bodyFormat}
                onChange={(e) => setBodyFormat(e.target.value as EmailBodyType)}
                className="h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-xs font-light text-white"
              >
                <option value="text">Plain Text</option>
                <option value="html">HTML (Optional)</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label htmlFor="camp-batch">Batch Size (max 50)</Label>
              <Input
                id="camp-batch"
                type="number"
                min={1}
                max={50}
                value={batchSize}
                onChange={(e) => setBatchSize(Number(e.target.value) || 20)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="camp-rpm">Max Rate / Min</Label>
              <Input
                id="camp-rpm"
                type="number"
                min={1}
                max={120}
                value={ratePerMinute}
                onChange={(e) => setRatePerMinute(Number(e.target.value) || 30)}
              />
            </div>
          </div>

          <div className="space-y-1">
            <Label htmlFor="camp-schedule-at">
              Schedule Send Time (Optional)
            </Label>
            <div className="flex items-center gap-2">
              <Input
                id="camp-schedule-at"
                type="datetime-local"
                value={scheduledAt}
                onChange={(e) => setScheduledAt(e.target.value)}
              />
              {scheduledAt && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setScheduledAt("")}
                >
                  Clear
                </Button>
              )}
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs font-light text-[#A1A1AA]">
            <input
              type="checkbox"
              checked={unsubscribeEnabled}
              onChange={(e) => setUnsubscribeEnabled(e.target.checked)}
              className="h-4 w-4 accent-[#6366F1]"
            />
            Automatically include workspace-signed unsubscribe footer link
          </label>
        </div>

        <div className="border border-white/10 bg-[#0F0F11] p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-normal text-white">
              2. Template Editor & AI Personalization
            </h2>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setAiModalOpen(true)}
            >
              <Sparkles className="h-3.5 w-3.5 text-[#6366F1]" />
              Generate Campaign Email with AI
            </Button>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="camp-subject">Subject Template *</Label>
            <Input
              id="camp-subject"
              placeholder='Hello {{name | default: "there"}}, an opportunity for {{company}}'
              value={subjectTemplate}
              onChange={(e) => setSubjectTemplate(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Label htmlFor="camp-body">Email Body Template *</Label>
              <span className="text-[11px] text-[#71717A]">
                Click placeholder to insert:
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5 pb-1">
              {placeholders.map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => insertPlaceholder(p)}
                  className="border border-white/10 bg-[#18181B] px-2 py-0.5 font-mono-light text-[11px] text-[#A1A1AA] hover:border-[#6366F1] hover:text-white"
                >
                  {`{{${p}}}`}
                </button>
              ))}
            </div>
            <textarea
              id="camp-body"
              rows={7}
              value={bodyTemplate}
              onChange={(e) => setBodyTemplate(e.target.value)}
              placeholder='<p>Hello {{name | default: "there"}},</p><p>We noticed {{company}}...</p>'
              className="w-full border border-white/10 bg-[#0A0A0A] p-3 text-xs font-light text-white focus:border-[#6366F1] focus:outline-none"
            />
          </div>

          <AttachmentPicker
            attachments={attachments}
            provider={selectedAccount?.provider}
            onChange={setAttachments}
          />
        </div>
      </div>

      <div className="border border-white/10 bg-[#0F0F11] p-6 space-y-5">
        <h2 className="text-sm font-normal text-white">
          3. Import & Validate Recipients (.xlsx, .xls, .csv)
        </h2>
        <RecipientUploader
          importData={importData}
          onImportParsed={(data) => setImportData(data)}
        />
        {importData && (
          <ColumnMapper
            importData={importData}
            isApplying={isApplyingImport}
            onApplyMapping={handleApplyImport}
          />
        )}
        {validation && <RecipientValidationSummary summary={validation} />}
        {campaign && (
          <RecipientPreviewTable
            campaignId={campaign.id}
            refreshKey={refreshCounter}
            editable
            onCampaignChanged={(c) => {
              setCampaign(c);
              setRefreshCounter((n) => n + 1);
            }}
            onRecipientsMutated={() => {
              void getCampaign(campaign.id).then((r) => setCampaign(r.data)).catch(() => {});
              void validateCampaign(campaign.id).then((v) => setValidation(v.data)).catch(() => {});
              setRefreshCounter((n) => n + 1);
            }}
          />
        )}
      </div>

      {campaign && (
        <IndividualSendingPreview
          campaign={campaign}
          sendingMode={sendingMode}
          senderLabel={
            selectedAccount
              ? `${selectedAccount.email_address} (${selectedAccount.provider.toUpperCase()})`
              : campaign.sender_email || "Not selected"
          }
          validation={validation}
          refreshTrigger={refreshCounter}
        />
      )}

      <CampaignAIGeneratorModal
        open={aiModalOpen}
        availablePlaceholders={placeholders}
        onClose={() => setAiModalOpen(false)}
        onApplyTemplate={(subj, body) => {
          setSubjectTemplate(subj);
          setBodyTemplate(body);
        }}
      />

      {campaign && (
        <CampaignReviewDialog
          open={reviewOpen}
          campaign={campaign}
          validation={validation}
          scheduledAt={scheduledAt}
          submitError={reviewError}
          isSubmitting={isSending}
          onScheduledAtChange={setScheduledAt}
          onClose={() => setReviewOpen(false)}
          onConfirmSend={handleConfirmSend}
        />
      )}
    </div>
  );
}
