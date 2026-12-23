import { Download, FileWarning, Loader2, X } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { DocumentPreviewData } from "@/types/document";

interface DocumentPreviewModalProps {
  isOpen: boolean;
  isLoading: boolean;
  error: string | null;
  preview: DocumentPreviewData | null;
  onClose: () => void;
  onDownload: (documentId: string) => void;
}

export function DocumentPreviewModal({
  isOpen,
  isLoading,
  error,
  preview,
  onClose,
  onDownload,
}: DocumentPreviewModalProps) {
  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={preview ? `Preview ${preview.original_filename}` : "Document Preview"}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
    >
      <div className="flex max-h-[90vh] w-full max-w-4xl flex-col border border-white/15 bg-[#0F0F11]">
        <div className="flex items-center justify-between gap-4 border-b border-white/10 px-5 py-4">
          <div className="min-w-0">
            <p className="font-mono-light text-[11px] uppercase tracking-[0.16em] text-[#71717A]">
              Secure Document Preview
            </p>
            <h3 className="mt-1 truncate text-base font-normal text-white">
              {preview?.original_filename ?? "Loading preview..."}
            </h3>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {preview && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onDownload(preview.document_id)}
              >
                <Download className="h-3.5 w-3.5" />
                Download
              </Button>
            )}
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Close preview"
              onClick={onClose}
            >
              <X className="h-4 w-4" />
            </Button>
          </div>
        </div>

        <div className="flex-1 overflow-auto bg-[#0A0A0A] p-5">
          {isLoading && (
            <div className="flex h-64 flex-col items-center justify-center gap-3 text-sm font-light text-[#A1A1AA]">
              <Loader2 className="h-5 w-5 animate-spin text-[#6366F1]" />
              Generating signed preview URL...
            </div>
          )}

          {!isLoading && error && (
            <Alert variant="error" className="text-sm">
              {error}
            </Alert>
          )}

          {!isLoading && !error && preview && !preview.preview_supported && (
            <div className="flex flex-col items-center justify-center border border-white/10 bg-[#0F0F11] px-6 py-12 text-center">
              <FileWarning className="h-8 w-8 text-[#6366F1]" />
              <p className="mt-4 text-sm font-normal text-white">
                Preview unavailable for .{preview.file_extension.toUpperCase()}
              </p>
              <p className="mt-1.5 max-w-md text-xs font-light text-[#A1A1AA]">
                {preview.message ??
                  "Download this document to open it in a compatible local application."}
              </p>
              <Button
                type="button"
                size="sm"
                className="mt-5"
                onClick={() => onDownload(preview.document_id)}
              >
                <Download className="h-3.5 w-3.5" />
                Download File
              </Button>
            </div>
          )}

          {!isLoading && !error && preview && preview.preview_supported && (
            <>
              {preview.preview_kind === "image" && preview.signed_url && (
                <div className="flex justify-center">
                  <img
                    src={preview.signed_url}
                    alt={preview.original_filename}
                    className="max-h-[70vh] w-auto border border-white/10 object-contain"
                  />
                </div>
              )}

              {preview.preview_kind === "pdf" && preview.signed_url && (
                <iframe
                  title={`PDF preview for ${preview.original_filename}`}
                  src={preview.signed_url}
                  className="h-[70vh] w-full border border-white/10 bg-white"
                />
              )}

              {preview.preview_kind === "text" && (
                <pre className="max-h-[70vh] overflow-auto whitespace-pre-wrap break-words border border-white/10 bg-[#18181B] p-4 font-mono-light text-xs leading-relaxed text-white/90">
                  {preview.text_content ??
                    "Text preview could not be loaded inline. Use Download instead."}
                </pre>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
