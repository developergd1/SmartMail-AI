import { useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileUp,
  Loader2,
  RotateCcw,
  Trash2,
  Upload,
} from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { uploadSingleFileSignedFlow } from "@/services/document.service";
import type { DocumentConfig, LocalUploadQueueItem } from "@/types/document";
import { formatFileSize } from "@/utils/file";

interface DocumentUploadPanelProps {
  config: DocumentConfig | null;
  fileInputRef: React.RefObject<HTMLInputElement>;
  onUploadCompleted: () => void;
}

const MAX_CONCURRENT_UPLOADS = 3;

export function DocumentUploadPanel({
  config,
  fileInputRef,
  onUploadCompleted,
}: DocumentUploadPanelProps) {
  const [queue, setQueue] = useState<LocalUploadQueueItem[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [batchError, setBatchError] = useState<string | null>(null);
  const activeCountRef = useRef(0);
  const queueRef = useRef<LocalUploadQueueItem[]>([]);

  const updateQueue = (
    updater: (prev: LocalUploadQueueItem[]) => LocalUploadQueueItem[]
  ) => {
    setQueue((prev) => {
      const next = updater(prev);
      queueRef.current = next;
      return next;
    });
  };

  const runWorkerPool = () => {
    while (activeCountRef.current < MAX_CONCURRENT_UPLOADS) {
      const nextItem = queueRef.current.find((item) => item.status === "queued");
      if (!nextItem) break;

      activeCountRef.current += 1;
      const targetId = nextItem.localId;

      updateQueue((prev) =>
        prev.map((item) =>
          item.localId === targetId
            ? { ...item, status: "uploading", progress: 5, error: null }
            : item
        )
      );

      void uploadSingleFileSignedFlow(nextItem.file, (pct) => {
        updateQueue((prev) =>
          prev.map((item) =>
            item.localId === targetId ? { ...item, progress: pct } : item
          )
        );
      })
        .then((res) => {
          updateQueue((prev) =>
            prev.map((item) =>
              item.localId === targetId
                ? {
                    ...item,
                    status: "completed",
                    progress: 100,
                    error: null,
                    uploadedDocument: res.data,
                  }
                : item
            )
          );
          onUploadCompleted();
        })
        .catch((err) => {
          const message =
            err instanceof Error ? err.message : "Upload failed. Retry.";
          updateQueue((prev) =>
            prev.map((item) =>
              item.localId === targetId
                ? { ...item, status: "failed", error: message }
                : item
            )
          );
        })
        .finally(() => {
          activeCountRef.current = Math.max(0, activeCountRef.current - 1);
          runWorkerPool();
        });
    }
  };

  const enqueueFiles = (fileList: FileList | File[]) => {
    setBatchError(null);
    const incoming = Array.from(fileList);
    if (incoming.length === 0) return;

    const maxBatch = config?.max_files_per_upload ?? 10;
    if (incoming.length > maxBatch) {
      setBatchError(
        `You can select up to ${maxBatch} files at once. Only the first ${maxBatch} files were queued.`
      );
    }
    const bounded = incoming.slice(0, maxBatch);

    const maxBytes = (config?.max_file_size_mb ?? 25) * 1024 * 1024;
    const newItems: LocalUploadQueueItem[] = bounded.map((file) => {
      const oversize = file.size > maxBytes;
      const empty = file.size <= 0;
      const preError = empty
        ? "File is empty (0 bytes)."
        : oversize
          ? `Exceeds maximum size of ${config?.max_file_size_mb ?? 25} MB.`
          : null;
      return {
        localId: `${file.name}-${file.size}-${Date.now()}-${Math.random()}`,
        file,
        filename: file.name,
        fileSize: file.size,
        fileType: file.type || "unknown",
        progress: 0,
        status: preError ? "failed" : "queued",
        error: preError,
        uploadedDocument: null,
      };
    });

    updateQueue((prev) => [...newItems, ...prev]);
    window.setTimeout(() => runWorkerPool(), 0);
  };

  const handleRetry = (localId: string) => {
    updateQueue((prev) =>
      prev.map((item) =>
        item.localId === localId && item.status === "failed"
          ? { ...item, status: "queued", progress: 0, error: null }
          : item
      )
    );
    window.setTimeout(() => runWorkerPool(), 0);
  };

  const handleClearFinished = () => {
    updateQueue((prev) => prev.filter((item) => item.status === "uploading" || item.status === "queued"));
  };

  const totalSelected = queue.length;
  const uploadingCount = queue.filter(
    (item) => item.status === "uploading" || item.status === "queued"
  ).length;
  const succeededCount = queue.filter((item) => item.status === "completed").length;
  const failedCount = queue.filter((item) => item.status === "failed").length;

  return (
    <section
      aria-label="Upload documents"
      className="border border-white/10 bg-[#0F0F11] p-5"
    >
      <div
        data-testid="document-dropzone"
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={(e) => {
          e.preventDefault();
          setIsDragging(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          if (e.dataTransfer.files?.length) {
            enqueueFiles(e.dataTransfer.files);
          }
        }}
        className={`flex flex-col items-center justify-center border border-dashed px-6 py-8 text-center transition-colors ${
          isDragging
            ? "border-[#6366F1] bg-[#6366F1]/10"
            : "border-white/15 bg-[#0A0A0A] hover:border-white/30"
        }`}
      >
        <span className="flex h-10 w-10 items-center justify-center border border-white/10 bg-[#18181B]">
          <Upload className="h-4 w-4 text-[#6366F1]" />
        </span>

        <h2 className="mt-4 text-sm font-normal text-white">
          Drag and drop files here, or browse from your device
        </h2>
        <p className="mt-1.5 text-xs font-light text-[#A1A1AA]">
          Supports PDF, DOC, DOCX, XLS, XLSX, PPT, PPTX, CSV, TXT, RTF, JPG, PNG, and WEBP (max{" "}
          {config?.max_file_size_mb ?? 25} MB per file, up to{" "}
          {config?.max_files_per_upload ?? 10} files per batch).
        </p>

        <input
          ref={fileInputRef}
          data-testid="document-file-input"
          type="file"
          multiple
          className="hidden"
          accept=".pdf,.doc,.docx,.txt,.rtf,.xls,.xlsx,.csv,.ppt,.pptx,.jpg,.jpeg,.png,.webp"
          onChange={(e) => {
            if (e.target.files?.length) {
              enqueueFiles(e.target.files);
              e.target.value = "";
            }
          }}
        />

        <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
          <Button
            type="button"
            size="sm"
            onClick={() => fileInputRef.current?.click()}
          >
            <FileUp className="h-3.5 w-3.5" />
            Select Files
          </Button>
          {queue.length > 0 && uploadingCount === 0 && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleClearFinished}
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear Queue
            </Button>
          )}
        </div>
      </div>

      {config && !config.cloudinary_configured && (
        <Alert variant="error" className="mt-4 text-xs">
          Cloudinary API Secret is not configured on the backend yet. Set{" "}
          <code>CLOUDINARY_API_SECRET</code> in <code>backend/.env</code> before
          uploading files.
        </Alert>
      )}

      {batchError && (
        <Alert variant="error" className="mt-4 text-xs">
          {batchError}
        </Alert>
      )}

      {queue.length > 0 && (
        <div className="mt-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-3 font-mono-light text-[11px] uppercase tracking-[0.14em] text-[#A1A1AA]">
            <span>Upload Queue</span>
            <div className="flex flex-wrap gap-3">
              <span>Selected: {totalSelected}</span>
              <span>Uploading: {uploadingCount}</span>
              <span className="text-emerald-300">Uploaded: {succeededCount}</span>
              {failedCount > 0 && (
                <span className="text-rose-300">Failed: {failedCount}</span>
              )}
            </div>
          </div>

          <ul className="divide-y divide-white/[0.06] border border-white/[0.06] bg-[#0A0A0A]">
            {queue.map((item) => (
              <li
                key={item.localId}
                className="flex flex-col justify-between gap-3 px-4 py-3 sm:flex-row sm:items-center"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate text-sm font-light text-white">
                      {item.filename}
                    </span>
                    <Badge
                      variant={
                        item.status === "completed"
                          ? "ok"
                          : item.status === "failed"
                            ? "error"
                            : "accent"
                      }
                    >
                      {item.status}
                    </Badge>
                  </div>
                  <p className="mt-1 font-mono-light text-[11px] text-[#71717A]">
                    {formatFileSize(item.fileSize)} • {item.fileType}
                  </p>

                  {item.status === "uploading" && (
                    <div className="mt-2 h-1.5 w-full bg-white/10">
                      <div
                        className="h-full bg-[#6366F1] transition-all"
                        style={{ width: `${item.progress}%` }}
                      />
                    </div>
                  )}

                  {item.error && (
                    <p className="mt-1.5 flex items-center gap-1.5 text-xs text-rose-300">
                      <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                      {item.error}
                    </p>
                  )}
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {item.status === "uploading" && (
                    <span className="flex items-center gap-1.5 font-mono-light text-xs text-[#A1A1AA]">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-[#6366F1]" />
                      {item.progress}%
                    </span>
                  )}
                  {item.status === "completed" && (
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  )}
                  {item.status === "failed" && item.fileSize > 0 && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => handleRetry(item.localId)}
                    >
                      <RotateCcw className="h-3 w-3" />
                      Retry
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
