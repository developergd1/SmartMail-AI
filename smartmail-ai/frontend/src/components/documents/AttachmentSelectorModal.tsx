import { useCallback, useEffect, useState } from "react";
import { Check, Loader2, Paperclip, Search, X } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  listDocuments,
  validateAttachments,
} from "@/services/document.service";
import type { DocumentItem, ValidatedAttachmentItem } from "@/types/document";
import { formatFileSize } from "@/utils/file";

interface AttachmentSelectorModalProps {
  isOpen: boolean;
  selectedAttachments: ValidatedAttachmentItem[];
  onClose: () => void;
  onConfirm: (attachments: ValidatedAttachmentItem[]) => void;
}

export function AttachmentSelectorModal({
  isOpen,
  selectedAttachments,
  onClose,
  onConfirm,
}: AttachmentSelectorModalProps) {
  const [search, setSearch] = useState("");
  const [fileType, setFileType] = useState("all");
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [isLoading, setIsLoading] = useState(false);
  const [isValidating, setIsValidating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setSelectedIds(new Set(selectedAttachments.map((item) => item.document_id)));
      setError(null);
    }
  }, [isOpen, selectedAttachments]);

  const fetchAvailable = useCallback(async () => {
    if (!isOpen) return;
    setIsLoading(true);
    setError(null);
    try {
      const res = await listDocuments({
        page: 1,
        limit: 50,
        search,
        fileType,
        status: "available",
      });
      setDocuments(res.data.items);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load workspace documents."
      );
    } finally {
      setIsLoading(false);
    }
  }, [isOpen, search, fileType]);

  useEffect(() => {
    void fetchAvailable();
  }, [fetchAvailable]);

  if (!isOpen) return null;

  const toggleSelection = (docId: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(docId)) next.delete(docId);
      else next.add(docId);
      return next;
    });
  };

  const handleConfirm = async () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) {
      onConfirm([]);
      onClose();
      return;
    }
    setIsValidating(true);
    setError(null);
    try {
      const res = await validateAttachments(ids);
      onConfirm(res.attachments);
      onClose();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to validate selected attachments."
      );
    } finally {
      setIsValidating(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Select documents to attach"
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-4"
    >
      <div className="flex max-h-[85vh] w-full max-w-2xl flex-col border border-white/15 bg-[#0F0F11]">
        <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
          <div>
            <p className="font-mono-light text-[11px] uppercase tracking-[0.16em] text-[#71717A]">
              Workspace Attachments
            </p>
            <h3 className="mt-1 text-base font-normal text-white">
              Select Available Documents ({selectedIds.size} selected)
            </h3>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Close document selector"
            onClick={onClose}
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <div className="flex flex-col gap-3 border-b border-white/10 px-5 py-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#71717A]" />
            <Input
              aria-label="Search documents to attach"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search filename..."
              className="pl-9"
            />
          </div>
          <select
            aria-label="Filter attachment file type"
            value={fileType}
            onChange={(e) => setFileType(e.target.value)}
            className="h-11 border border-white/10 bg-[#0A0A0A] px-3 text-sm text-white focus:border-[#6366F1] focus:outline-none"
          >
            <option value="all">All Types</option>
            <option value="pdf">PDF</option>
            <option value="document">Documents</option>
            <option value="spreadsheet">Spreadsheets</option>
            <option value="presentation">Presentations</option>
            <option value="image">Images</option>
          </select>
        </div>

        <div className="flex-1 overflow-auto p-5">
          {error && (
            <Alert variant="error" className="mb-3 text-xs">
              {error}
            </Alert>
          )}

          {isLoading ? (
            <div className="flex h-40 items-center justify-center gap-2 text-sm text-[#A1A1AA]">
              <Loader2 className="h-4 w-4 animate-spin text-[#6366F1]" />
              Loading workspace documents...
            </div>
          ) : documents.length === 0 ? (
            <p className="py-10 text-center text-sm font-light text-[#A1A1AA]">
              No available documents match your filter. Upload documents from the
              Documents section first.
            </p>
          ) : (
            <ul className="divide-y divide-white/[0.06] border border-white/10 bg-[#0A0A0A]">
              {documents.map((doc) => {
                const isChecked = selectedIds.has(doc.id);
                return (
                  <li key={doc.id}>
                    <label className="flex cursor-pointer items-center justify-between gap-3 px-4 py-3 hover:bg-white/[0.03]">
                      <div className="flex min-w-0 items-center gap-3">
                        <input
                          type="checkbox"
                          checked={isChecked}
                          onChange={() => toggleSelection(doc.id)}
                          className="h-4 w-4 accent-[#6366F1]"
                        />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-light text-white">
                            {doc.original_filename}
                          </p>
                          <p className="mt-0.5 font-mono-light text-[11px] text-[#71717A]">
                            .{doc.file_extension.toUpperCase()} •{" "}
                            {formatFileSize(doc.file_size)}
                          </p>
                        </div>
                      </div>
                      {isChecked ? (
                        <Badge variant="accent">
                          <Check className="h-3 w-3" />
                          Selected
                        </Badge>
                      ) : (
                        <Badge variant="ok">available</Badge>
                      )}
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-white/10 px-5 py-4">
          <span className="font-mono-light text-xs text-[#A1A1AA]">
            Only workspace-verified available files can be attached.
          </span>
          <div className="flex gap-2">
            <Button type="button" variant="outline" size="sm" onClick={onClose}>
              Cancel
            </Button>
            <Button
              type="button"
              size="sm"
              disabled={isValidating}
              onClick={() => void handleConfirm()}
            >
              {isValidating ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Paperclip className="h-3.5 w-3.5" />
              )}
              Attach Selected ({selectedIds.size})
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
