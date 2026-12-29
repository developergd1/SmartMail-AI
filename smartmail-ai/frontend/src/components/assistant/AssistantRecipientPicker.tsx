import { useMemo, useRef, useState } from "react";
import { Upload } from "lucide-react";

import {
  parseRecipientInput,
  RecipientInput,
} from "@/components/email/RecipientInput";
import { SpreadsheetRecipientPicker } from "@/components/email/SpreadsheetRecipientPicker";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { extractRecipientsFromFile } from "@/services/aiAssistant.service";
import type { AiRecipientExtractData } from "@/types/aiAssistant.types";

interface AssistantRecipientPickerProps {
  manualTo: string;
  manualCc: string;
  manualBcc: string;
  selectedFileEmails: string[];
  fileTargetField: "to" | "bcc";
  onManualToChange: (value: string) => void;
  onManualCcChange: (value: string) => void;
  onManualBccChange: (value: string) => void;
  onSelectedFileEmailsChange: (emails: string[]) => void;
  onFileTargetFieldChange: (target: "to" | "bcc") => void;
  sendIndividually?: boolean;
  onSendIndividuallyChange?: (value: boolean) => void;
  inputClassName?: string;
}

export function AssistantRecipientPicker({
  manualTo,
  manualCc,
  manualBcc,
  selectedFileEmails,
  fileTargetField,
  onManualToChange,
  onManualCcChange,
  onManualBccChange,
  onSelectedFileEmailsChange,
  onFileTargetFieldChange,
  sendIndividually = true,
  onSendIndividuallyChange,
  inputClassName,
}: AssistantRecipientPickerProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [showCcBcc, setShowCcBcc] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [extractResult, setExtractResult] =
    useState<AiRecipientExtractData | null>(null);

  const toParsed = useMemo(() => parseRecipientInput(manualTo), [manualTo]);
  const ccParsed = useMemo(() => parseRecipientInput(manualCc), [manualCc]);
  const bccParsed = useMemo(() => parseRecipientInput(manualBcc), [manualBcc]);

  const totalUniqueCount = useMemo(() => {
    return new Set([
      ...toParsed.valid,
      ...ccParsed.valid,
      ...bccParsed.valid,
      ...selectedFileEmails,
    ]).size;
  }, [toParsed.valid, ccParsed.valid, bccParsed.valid, selectedFileEmails]);

  const handleFileUpload = async (file: File | undefined) => {
    if (!file) return;
    setUploadError(null);
    setIsUploading(true);
    try {
      const res = await extractRecipientsFromFile(file);
      setExtractResult(res.data);
      const autoSelected = res.data.recipients.map((item) => item.email);
      onSelectedFileEmailsChange(autoSelected);
    } catch (err) {
      setUploadError(
        err instanceof Error
          ? err.message
          : "Failed to extract recipient emails from the uploaded file."
      );
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-medium text-white">
            Recipients
          </span>
          <div className="flex items-center gap-2">
            <Badge variant="neutral">
              {totalUniqueCount} Total Recipient{totalUniqueCount === 1 ? "" : "s"}
            </Badge>
            <button
              type="button"
              onClick={() => setShowCcBcc((prev) => !prev)}
              className="text-xs font-medium text-[#6366F1] hover:underline"
            >
              {showCcBcc ? "Hide CC / BCC" : "+ Add CC / BCC"}
            </button>
          </div>
        </div>

        <RecipientInput
          id="ai-send-to"
          label="To (type one or more emails separated by commas)"
          value={manualTo}
          placeholder="@gmail.com"
          onChange={onManualToChange}
          inputClassName={inputClassName}
        />

        {showCcBcc && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <RecipientInput
              id="ai-send-cc"
              label="CC"
              value={manualCc}
              placeholder="@gmail.com"
              onChange={onManualCcChange}
              inputClassName={inputClassName}
            />
            <RecipientInput
              id="ai-send-bcc"
              label="BCC"
              value={manualBcc}
              placeholder="@gmail.com"
              onChange={onManualBccChange}
              inputClassName={inputClassName}
            />
          </div>
        )}

        {totalUniqueCount > 1 && onSendIndividuallyChange && (
          <div className="border border-white/10 bg-[#0F0F11] px-3.5 py-2.5">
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
                  onClick={() => onSendIndividuallyChange(!sendIndividually)}
                  className={`mt-0.5 inline-flex h-5 w-9 shrink-0 items-center border transition-colors ${
                    sendIndividually
                      ? "border-[#6366F1] bg-[#6366F1] justify-end"
                      : "border-white/20 bg-[#0A0A0A] justify-start"
                  }`}
                >
                  <span className="mx-0.5 h-3.5 w-3.5 bg-white" />
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="border border-white/10 bg-[#0A0A0A] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-sm font-medium text-white">
              Or Upload CSV / Excel File
            </p>
            <p className="mt-0.5 text-xs text-[#A1A1AA]">
              Upload `.csv`, `.xlsx`, or `.xls` to extract and select recipient emails.
            </p>
          </div>
          <div>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.xlsx,.xls"
              aria-label="Upload CSV or Excel recipients"
              className="hidden"
              onChange={(e) => {
                void handleFileUpload(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isUploading}
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload className="h-3.5 w-3.5" />
              {isUploading ? "Extracting..." : "Upload CSV / Excel"}
            </Button>
          </div>
        </div>

        <SpreadsheetRecipientPicker
          extractResult={extractResult}
          selectedEmails={selectedFileEmails}
          targetField={fileTargetField}
          totalUniqueCount={totalUniqueCount}
          uploadError={uploadError}
          onSelectedEmailsChange={onSelectedFileEmailsChange}
          onTargetFieldChange={onFileTargetFieldChange}
          onExtractResultChange={setExtractResult}
          onClearFile={() => {
            setExtractResult(null);
            setUploadError(null);
            onSelectedFileEmailsChange([]);
          }}
        />
      </div>
    </div>
  );
}
