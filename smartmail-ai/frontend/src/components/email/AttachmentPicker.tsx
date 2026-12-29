import { useRef, useState } from "react";
import { Paperclip, Upload, X } from "lucide-react";

import { AttachmentSelectorModal } from "@/components/documents/AttachmentSelectorModal";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { uploadSingleFileSignedFlow } from "@/services/document.service";
import type { ValidatedAttachmentItem } from "@/types/document";
import type { EmailProvider } from "@/types/emailAccount";
import { formatFileSize } from "@/utils/file";

interface AttachmentPickerProps {
  attachments: ValidatedAttachmentItem[];
  provider?: EmailProvider;
  onChange: (attachments: ValidatedAttachmentItem[]) => void;
}

const PROVIDER_LIMIT_MB: Record<EmailProvider, number> = {
  gmail: 25,
  outlook: 3,
  smtp: 20,
};

export function AttachmentPicker({
  attachments,
  provider,
  onChange,
}: AttachmentPickerProps) {
  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const [selectorOpen, setSelectorOpen] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);

  const totalSizeBytes = attachments.reduce(
    (sum, item) => sum + item.file_size,
    0
  );
  const maxLimitMb = provider ? Math.min(20, PROVIDER_LIMIT_MB[provider]) : 20;
  const exceedsProviderLimit = totalSizeBytes > maxLimitMb * 1024 * 1024;

  const handleRemoveAttachment = (documentId: string) => {
    onChange(attachments.filter((item) => item.document_id !== documentId));
  };

  const handleDirectUpload = async (fileList: FileList | null) => {
    const files = fileList ? Array.from(fileList) : [];
    if (files.length === 0) return;

    setUploadError(null);
    setUploadNotice(null);
    setIsUploading(true);
    setUploadProgress(0);

    const newlyAttached: ValidatedAttachmentItem[] = [];
    try {
      for (const file of files) {
        const res = await uploadSingleFileSignedFlow(file, (pct) => {
          setUploadProgress(pct);
        });
        const doc = res.data;
        newlyAttached.push({
          document_id: doc.id,
          original_filename: doc.original_filename,
          file_extension: doc.file_extension,
          mime_type: doc.mime_type,
          file_size: doc.file_size,
          document_status: doc.document_status,
        });
      }

      const existingIds = new Set(attachments.map((item) => item.document_id));
      const merged = [
        ...attachments,
        ...newlyAttached.filter((item) => !existingIds.has(item.document_id)),
      ];
      onChange(merged);
      setUploadNotice(
        newlyAttached.length === 1
          ? `Uploaded "${newlyAttached[0].original_filename}" (saved to Documents & attached).`
          : `Uploaded ${newlyAttached.length} documents (saved to Documents & attached).`
      );
    } catch (err) {
      setUploadError(
        err instanceof Error
          ? err.message
          : "Failed to upload document."
      );
    } finally {
      setIsUploading(false);
      setUploadProgress(0);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-white">
            Attached Documents ({attachments.length})
          </p>
          <p className="mt-1 text-sm font-normal text-[#A1A1AA]">
            Upload directly from your device (auto-saved to Documents) or pick from your library
            {attachments.length > 0
              ? ` • Total: ${formatFileSize(totalSizeBytes)} / ${maxLimitMb} MB`
              : ` (Max ${maxLimitMb} MB)`}
            .
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={uploadInputRef}
            type="file"
            multiple
            aria-label="Upload document directly"
            className="hidden"
            onChange={(e) => {
              void handleDirectUpload(e.target.files);
              e.target.value = "";
            }}
          />
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={isUploading}
            onClick={() => uploadInputRef.current?.click()}
          >
            <Upload className="h-4 w-4" />
            {isUploading ? `Uploading (${uploadProgress}%)` : "Upload Document"}
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isUploading}
            onClick={() => setSelectorOpen(true)}
          >
            <Paperclip className="h-4 w-4" />
            Attach Document
          </Button>
        </div>
      </div>

      {uploadError && (
        <Alert variant="error" className="text-sm">
          {uploadError}
        </Alert>
      )}
      {uploadNotice && (
        <Alert variant="success" className="text-sm">
          {uploadNotice}
        </Alert>
      )}

      {exceedsProviderLimit && (
        <Alert variant="error" className="text-sm">
          Total attachment size exceeds the {maxLimitMb} MB limit for{" "}
          {provider ? provider.toUpperCase() : "this account"}. Remove an
          attachment before sending.
        </Alert>
      )}

      {attachments.length > 0 && (
        <ul
          aria-label="Selected email attachments"
          className="divide-y divide-white/[0.06] border border-white/10 bg-[#0A0A0A]"
        >
          {attachments.map((item) => (
            <li
              key={item.document_id}
              className="flex items-center justify-between gap-3 px-4 py-3"
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-white">
                  {item.original_filename}
                </p>
                <p className="mt-0.5 text-xs text-[#A1A1AA]">
                  .{item.file_extension.toUpperCase()} •{" "}
                  {formatFileSize(item.file_size)}
                </p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                aria-label={`Remove ${item.original_filename}`}
                onClick={() => handleRemoveAttachment(item.document_id)}
              >
                <X className="h-4 w-4" />
                Remove
              </Button>
            </li>
          ))}
        </ul>
      )}

      <AttachmentSelectorModal
        isOpen={selectorOpen}
        selectedAttachments={attachments}
        onClose={() => setSelectorOpen(false)}
        onConfirm={(validated) => onChange(validated)}
      />
    </div>
  );
}
