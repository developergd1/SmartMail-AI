import { useRef, useState } from "react";
import { FileSpreadsheet, Upload } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { uploadRagDataset } from "@/services/rag.service";
import type { UploadedDatasetItem } from "@/types/rag.types";

interface DatasetUploaderProps {
  onUploaded: (dataset: UploadedDatasetItem) => void;
}

export function DatasetUploader({ onUploaded }: DatasetUploaderProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    setIsUploading(true);
    try {
      const res = await uploadRagDataset(file);
      onUploaded(res.data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to upload and analyze dataset."
      );
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="border border-white/10 bg-[#0A0A0A] p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <FileSpreadsheet className="h-4 w-4 text-[#6366F1]" />
          <div>
            <p className="text-xs font-medium text-white">
              Upload Recipient Dataset (.xlsx, .xls, .csv)
            </p>
            <p className="text-[11px] font-light text-[#A1A1AA]">
              Extracts structured rows into MongoDB for exact filtering, enrichment, and Individual Bulk Sending.
            </p>
          </div>
        </div>

        <div>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.xlsx,.xls"
            aria-label="Upload RAG recipient dataset"
            className="hidden"
            onChange={(e) => {
              void handleFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isUploading}
            onClick={() => inputRef.current?.click()}
          >
            <Upload className="h-3.5 w-3.5" />
            {isUploading ? "Analyzing..." : "Upload Excel / CSV"}
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="error" className="text-xs">
          {error}
        </Alert>
      )}
    </div>
  );
}
