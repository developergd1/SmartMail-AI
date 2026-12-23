import { Loader2, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { DocumentItem } from "@/types/document";

interface DeleteDocumentDialogProps {
  document: DocumentItem | null;
  isDeleting: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function DeleteDocumentDialog({
  document,
  isDeleting,
  onCancel,
  onConfirm,
}: DeleteDocumentDialogProps) {
  if (!document) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Confirm document deletion"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
    >
      <div className="w-full max-w-md border border-white/15 bg-[#0F0F11] p-6">
        <p className="font-mono-light text-[11px] uppercase tracking-[0.16em] text-rose-300">
          Delete Document
        </p>
        <h3 className="mt-2 text-lg font-normal text-white">
          Remove "{document.original_filename}"?
        </h3>
        <p className="mt-2 text-xs font-light leading-relaxed text-[#A1A1AA]">
          This permanently deletes the file from Cloudinary storage and marks its
          workspace record deleted. It will no longer be available for preview,
          download, or email attachments.
        </p>

        <div className="mt-6 flex justify-end gap-3">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isDeleting}
            onClick={onCancel}
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            className="border-rose-500 bg-rose-600 hover:bg-rose-700"
            disabled={isDeleting}
            onClick={onConfirm}
          >
            {isDeleting ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Trash2 className="h-3.5 w-3.5" />
            )}
            Confirm Delete
          </Button>
        </div>
      </div>
    </div>
  );
}
