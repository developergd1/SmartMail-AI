import { useRef, useState } from "react";
import { FileSpreadsheet, Upload } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  switchImportWorksheets,
  uploadRecipientSpreadsheet,
} from "@/services/campaign.service";
import type { SpreadsheetImportData } from "@/types/campaign.types";

interface RecipientUploaderProps {
  importData: SpreadsheetImportData | null;
  onImportParsed: (data: SpreadsheetImportData) => void;
}

export function RecipientUploader({
  importData,
  onImportParsed,
}: RecipientUploaderProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    setIsUploading(true);
    try {
      const res = await uploadRecipientSpreadsheet(file);
      onImportParsed(res.data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to parse uploaded file."
      );
    } finally {
      setIsUploading(false);
    }
  };

  const handleSheetToggle = async (sheetName: string) => {
    if (!importData) return;
    setError(null);
    setIsUploading(true);
    try {
      const res = await switchImportWorksheets(importData.import_id, [sheetName]);
      onImportParsed(res.data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to switch worksheet."
      );
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          void handleFile(e.dataTransfer.files?.[0]);
        }}
        className={`border border-dashed p-6 text-center transition-colors ${
          isDragging
            ? "border-[#6366F1] bg-[#6366F1]/10"
            : "border-white/15 bg-[#0A0A0A]"
        }`}
      >
        <FileSpreadsheet className="mx-auto h-7 w-7 text-[#6366F1]" />
        <p className="mt-3 text-sm font-normal text-white">
          Import Recipients (.xlsx, .xls, or .csv)
        </p>
        <p className="mt-1 text-xs font-light text-[#A1A1AA]">
          Drag and drop your spreadsheet here, or browse from your computer. Uploading never sends emails automatically.
        </p>
        <input
          ref={inputRef}
          type="file"
          accept=".xlsx,.xls,.csv"
          aria-label="Upload recipient spreadsheet"
          className="hidden"
          onChange={(e) => {
            void handleFile(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <div className="mt-4">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isUploading}
            onClick={() => inputRef.current?.click()}
          >
            <Upload className="h-3.5 w-3.5" />
            {isUploading ? "Parsing Spreadsheet..." : "Select Spreadsheet"}
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="error" className="text-xs">
          {error}
        </Alert>
      )}

      {importData && (
        <div className="border border-white/10 bg-[#0A0A0A] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-normal text-white">
                {importData.filename}
              </span>
              <Badge variant="accent">
                {importData.file_format.toUpperCase()}
              </Badge>
              <Badge variant="neutral">
                {importData.total_rows.toLocaleString()} row(s)
              </Badge>
            </div>
          </div>

          {importData.sheet_names.length > 1 && (
            <div className="space-y-2 border-t border-white/10 pt-3">
              <p className="font-mono-light text-[11px] uppercase tracking-wider text-[#A1A1AA]">
                Select Worksheet
              </p>
              <div className="flex flex-wrap gap-2">
                {importData.sheet_names.map((sheet) => {
                  const active = importData.selected_sheets.includes(sheet);
                  return (
                    <Button
                      key={sheet}
                      type="button"
                      size="sm"
                      variant={active ? "primary" : "outline"}
                      disabled={isUploading}
                      onClick={() => void handleSheetToggle(sheet)}
                    >
                      {sheet}
                    </Button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
