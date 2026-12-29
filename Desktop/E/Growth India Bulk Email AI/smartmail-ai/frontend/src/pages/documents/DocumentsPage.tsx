import { useCallback, useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileText,
  FileUp,
  RefreshCw,
  Search,
  Trash2,
} from "lucide-react";

import { DeleteDocumentDialog } from "@/components/documents/DeleteDocumentDialog";
import { DocumentPreviewModal } from "@/components/documents/DocumentPreviewModal";
import { DocumentUploadPanel } from "@/components/documents/DocumentUploadPanel";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  deleteDocument,
  downloadDocumentWithFilename,
  getDocumentConfig,
  getDocumentPreview,
  listDocuments,
} from "@/services/document.service";
import type {
  DocumentConfig,
  DocumentItem,
  DocumentPreviewData,
} from "@/types/document";
import { formatFileSize } from "@/utils/file";

function statusBadgeVariant(status: DocumentItem["document_status"]) {
  if (status === "available") return "ok";
  if (status === "failed" || status === "rejected") return "error";
  if (status === "pending_upload" || status === "uploading" || status === "deletion_pending") {
    return "accent";
  }
  return "neutral";
}

export function DocumentsPage() {
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [config, setConfig] = useState<DocumentConfig | null>(null);
  const [items, setItems] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);

  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [fileType, setFileType] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sortOption, setSortOption] = useState("created_at:desc");

  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewData, setPreviewData] = useState<DocumentPreviewData | null>(null);

  const [deleteTarget, setDeleteTarget] = useState<DocumentItem | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);

  const [sortBy, sortOrder] = sortOption.split(":") as [
    "created_at" | "filename" | "file_size",
    "asc" | "desc",
  ];

  const loadConfig = useCallback(async () => {
    try {
      const cfg = await getDocumentConfig();
      setConfig(cfg);
    } catch {
      // Non-fatal; upload endpoints still report backend readiness cleanly.
    }
  }, []);

  const fetchDocuments = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);
    try {
      const res = await listDocuments({
        page,
        limit: 10,
        search: searchQuery,
        fileType,
        status: statusFilter,
        sortBy,
        sortOrder,
      });
      setItems(res.data.items);
      setTotal(res.data.total);
      setTotalPages(res.data.total_pages);
    } catch (err) {
      setLoadError(
        err instanceof Error
          ? err.message
          : "Unable to load workspace documents."
      );
    } finally {
      setIsLoading(false);
    }
  }, [page, searchQuery, fileType, statusFilter, sortBy, sortOrder]);

  useEffect(() => {
    void loadConfig();
  }, [loadConfig]);

  useEffect(() => {
    void fetchDocuments();
  }, [fetchDocuments]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setPage(1);
      setSearchQuery(searchInput);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const handleOpenPreview = async (doc: DocumentItem) => {
    setActionError(null);
    setPreviewOpen(true);
    setPreviewLoading(true);
    setPreviewError(null);
    setPreviewData(null);
    try {
      const res = await getDocumentPreview(doc.id);
      setPreviewData(res.data);
    } catch (err) {
      setPreviewError(
        err instanceof Error ? err.message : "Unable to load document preview."
      );
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleDownload = async (documentId: string) => {
    setActionError(null);
    setActionMessage(null);
    setDownloadingId(documentId);
    try {
      await downloadDocumentWithFilename(documentId);
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Unable to download document."
      );
    } finally {
      setDownloadingId(null);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setIsDeleting(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await deleteDocument(deleteTarget.id);
      setActionMessage(res.message);
      setDeleteTarget(null);
      await fetchDocuments();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Unable to delete document."
      );
    } finally {
      setIsDeleting(false);
    }
  };

  const hasActiveFilters =
    Boolean(searchQuery.trim()) ||
    fileType !== "all" ||
    statusFilter !== "all";

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border border-white/10 bg-[#0F0F11] p-6 sm:flex-row sm:items-center">
        <div>
          <p className="font-mono-light text-[11px] uppercase tracking-[0.18em] text-[#71717A]">
            04 // DOCUMENTS
          </p>
          <h1 className="mt-2 text-2xl font-light tracking-tight text-white">
            Documents
          </h1>
          <p className="mt-1.5 text-sm font-light text-[#A1A1AA]">
            Upload, organize, preview, download, and manage private documents inside your isolated workspace.
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void fetchDocuments()}
            disabled={isLoading}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button
            type="button"
            size="sm"
            onClick={() => fileInputRef.current?.click()}
          >
            <FileUp className="h-3.5 w-3.5" />
            Upload Documents
          </Button>
        </div>
      </div>

      {actionError && <Alert variant="error">{actionError}</Alert>}
      {actionMessage && <Alert variant="success">{actionMessage}</Alert>}

      <DocumentUploadPanel
        config={config}
        fileInputRef={fileInputRef}
        onUploadCompleted={() => void fetchDocuments()}
      />

      <section
        aria-label="Document filters and listing"
        className="border border-white/10 bg-[#0F0F11] p-5"
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <div className="relative md:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#71717A]" />
            <Input
              aria-label="Search documents by filename"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search documents by filename..."
              className="pl-9"
            />
          </div>

          <select
            aria-label="Filter by file type"
            value={fileType}
            onChange={(e) => {
              setPage(1);
              setFileType(e.target.value);
            }}
            className="h-11 border border-white/10 bg-[#0A0A0A] px-3 text-sm text-white focus:border-[#6366F1] focus:outline-none"
          >
            <option value="all">All File Types</option>
            <option value="pdf">PDF</option>
            <option value="image">Images (JPG, PNG, WEBP)</option>
            <option value="document">Documents (DOC, DOCX, TXT, RTF)</option>
            <option value="spreadsheet">Spreadsheets (XLS, XLSX, CSV)</option>
            <option value="presentation">Presentations (PPT, PPTX)</option>
          </select>

          <div className="flex gap-2">
            <select
              aria-label="Filter by document status"
              value={statusFilter}
              onChange={(e) => {
                setPage(1);
                setStatusFilter(e.target.value);
              }}
              className="h-11 w-1/2 border border-white/10 bg-[#0A0A0A] px-3 text-sm text-white focus:border-[#6366F1] focus:outline-none"
            >
              <option value="all">All Status</option>
              <option value="available">Available</option>
              <option value="pending_upload">Pending</option>
              <option value="failed">Failed</option>
              <option value="rejected">Rejected</option>
            </select>

            <select
              aria-label="Sort documents"
              value={sortOption}
              onChange={(e) => {
                setPage(1);
                setSortOption(e.target.value);
              }}
              className="h-11 w-1/2 border border-white/10 bg-[#0A0A0A] px-3 text-sm text-white focus:border-[#6366F1] focus:outline-none"
            >
              <option value="created_at:desc">Newest First</option>
              <option value="created_at:asc">Oldest First</option>
              <option value="filename:asc">Name (A-Z)</option>
              <option value="filename:desc">Name (Z-A)</option>
              <option value="file_size:desc">Largest First</option>
            </select>
          </div>
        </div>

        <div className="mt-5">
          {isLoading ? (
            <div className="space-y-3" aria-label="Loading documents">
              {[0, 1, 2].map((idx) => (
                <div
                  key={idx}
                  data-testid="document-row-skeleton"
                  className="h-16 animate-pulse border border-white/10 bg-[#0A0A0A]"
                />
              ))}
            </div>
          ) : loadError ? (
            <Alert
              variant="error"
              className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center"
            >
              <span>{loadError}</span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void fetchDocuments()}
              >
                Retry
              </Button>
            </Alert>
          ) : items.length === 0 ? (
            <div className="flex flex-col items-center justify-center border border-white/10 bg-[#0A0A0A] px-6 py-12 text-center">
              <span className="flex h-10 w-10 items-center justify-center border border-white/10 bg-[#18181B]">
                <FileText className="h-4 w-4 text-[#6366F1]" />
              </span>
              <h2 className="mt-4 text-base font-normal text-white">
                {hasActiveFilters
                  ? "No documents match your current filters."
                  : "No documents uploaded yet."}
              </h2>
              <p className="mt-1.5 max-w-md text-xs font-light text-[#A1A1AA]">
                {hasActiveFilters
                  ? "Try clearing your search query or adjusting the file type and status filters."
                  : "Upload your documents to securely store and access them whenever you need them."}
              </p>
              {!hasActiveFilters && (
                <Button
                  type="button"
                  size="sm"
                  className="mt-5"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <FileUp className="h-3.5 w-3.5" />
                  Upload Documents
                </Button>
              )}
            </div>
          ) : (
            <div className="overflow-x-auto border border-white/10 bg-[#0A0A0A]">
              <table className="w-full min-w-[680px] text-left text-sm">
                <thead className="border-b border-white/10 bg-[#18181B] font-mono-light text-[11px] uppercase tracking-[0.16em] text-[#71717A]">
                  <tr>
                    <th className="px-4 py-3 font-normal">Filename</th>
                    <th className="px-4 py-3 font-normal">Type</th>
                    <th className="px-4 py-3 font-normal">Size</th>
                    <th className="px-4 py-3 font-normal">Uploaded</th>
                    <th className="px-4 py-3 font-normal">Status</th>
                    <th className="px-4 py-3 text-right font-normal">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.06]">
                  {items.map((doc) => {
                    const isAvailable = doc.document_status === "available";
                    return (
                      <tr key={doc.id} className="hover:bg-white/[0.02]">
                        <td className="max-w-[260px] truncate px-4 py-3.5 font-light text-white">
                          {doc.original_filename}
                        </td>
                        <td className="px-4 py-3.5 font-mono-light text-xs uppercase text-[#A1A1AA]">
                          {doc.file_extension}
                        </td>
                        <td className="px-4 py-3.5 font-mono-light text-xs text-[#A1A1AA]">
                          {formatFileSize(doc.file_size)}
                        </td>
                        <td className="px-4 py-3.5 font-mono-light text-xs text-[#71717A]">
                          {new Date(doc.created_at).toLocaleDateString()}
                        </td>
                        <td className="px-4 py-3.5">
                          <Badge variant={statusBadgeVariant(doc.document_status)}>
                            {doc.document_status.replace(/_/g, " ")}
                          </Badge>
                        </td>
                        <td className="px-4 py-3.5">
                          <div className="flex justify-end gap-2">
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={!isAvailable}
                              onClick={() => void handleOpenPreview(doc)}
                              aria-label={`Preview ${doc.original_filename}`}
                            >
                              <Eye className="h-3.5 w-3.5" />
                              Preview
                            </Button>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={!isAvailable || downloadingId === doc.id}
                              onClick={() => void handleDownload(doc.id)}
                              aria-label={`Download ${doc.original_filename}`}
                            >
                              <Download className="h-3.5 w-3.5" />
                              Download
                            </Button>
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              onClick={() => setDeleteTarget(doc)}
                              aria-label={`Delete ${doc.original_filename}`}
                              className="text-rose-300 hover:bg-rose-500/10 hover:text-rose-200"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {total > 0 && (
          <div className="mt-4 flex flex-col items-center justify-between gap-3 border-t border-white/[0.06] pt-4 sm:flex-row">
            <span className="font-mono-light text-xs text-[#71717A]">
              Showing page {page} of {totalPages} ({total} total document
              {total === 1 ? "" : "s"})
            </span>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Previous
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        )}
      </section>

      <DocumentPreviewModal
        isOpen={previewOpen}
        isLoading={previewLoading}
        error={previewError}
        preview={previewData}
        onClose={() => setPreviewOpen(false)}
        onDownload={(id) => void handleDownload(id)}
      />

      <DeleteDocumentDialog
        document={deleteTarget}
        isDeleting={isDeleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => void handleConfirmDelete()}
      />
    </div>
  );
}
