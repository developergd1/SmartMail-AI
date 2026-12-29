import { useEffect, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import type { SpreadsheetImportData } from "@/types/campaign.types";

interface ColumnMapperProps {
  importData: SpreadsheetImportData;
  isApplying: boolean;
  onApplyMapping: (mapping: {
    emailColumn: string;
    nameColumn: string;
    companyColumn: string;
    designationColumn: string;
    excludeDuplicates: boolean;
  }) => Promise<void>;
}

export function ColumnMapper({
  importData,
  isApplying,
  onApplyMapping,
}: ColumnMapperProps) {
  const [emailColumn, setEmailColumn] = useState(
    importData.detected_mapping.email ?? ""
  );
  const [nameColumn, setNameColumn] = useState(
    importData.detected_mapping.name ?? ""
  );
  const [companyColumn, setCompanyColumn] = useState(
    importData.detected_mapping.company ?? ""
  );
  const [designationColumn, setDesignationColumn] = useState(
    importData.detected_mapping.designation ?? ""
  );
  const [excludeDuplicates, setExcludeDuplicates] = useState(true);

  useEffect(() => {
    setEmailColumn(importData.detected_mapping.email ?? "");
    setNameColumn(importData.detected_mapping.name ?? "");
    setCompanyColumn(importData.detected_mapping.company ?? "");
    setDesignationColumn(importData.detected_mapping.designation ?? "");
  }, [importData]);

  return (
    <div className="border border-white/10 bg-[#0F0F11] p-5 space-y-4">
      <div>
        <h3 className="text-sm font-normal text-white">Column Mapping</h3>
        <p className="mt-1 text-xs font-light text-[#A1A1AA]">
          Verify detected columns or adjust mappings manually before extracting recipients.
        </p>
      </div>

      {importData.mapping_uncertain && (
        <Alert variant="error" className="text-xs">
          Could not automatically identify the email column. Please select the correct Email Column below.
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="space-y-1.5">
          <Label htmlFor="map-email">Email Column *</Label>
          <select
            id="map-email"
            aria-label="Email Column"
            value={emailColumn}
            onChange={(e) => setEmailColumn(e.target.value)}
            className="h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-sm font-light text-white focus:border-[#6366F1] focus:outline-none"
          >
            <option value="">-- Select Email Column --</option>
            {importData.headers.map((h) => (
              <option key={h} value={h}>
                {h}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="map-name">Name Column</Label>
          <select
            id="map-name"
            aria-label="Name Column"
            value={nameColumn}
            onChange={(e) => setNameColumn(e.target.value)}
            className="h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-sm font-light text-white focus:border-[#6366F1] focus:outline-none"
          >
            <option value="">(None)</option>
            {importData.headers.map((h) => (
              <option key={h} value={h}>
                {h}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="map-company">Company Column</Label>
          <select
            id="map-company"
            aria-label="Company Column"
            value={companyColumn}
            onChange={(e) => setCompanyColumn(e.target.value)}
            className="h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-sm font-light text-white focus:border-[#6366F1] focus:outline-none"
          >
            <option value="">(None)</option>
            {importData.headers.map((h) => (
              <option key={h} value={h}>
                {h}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="map-designation">Designation Column</Label>
          <select
            id="map-designation"
            aria-label="Designation Column"
            value={designationColumn}
            onChange={(e) => setDesignationColumn(e.target.value)}
            className="h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-sm font-light text-white focus:border-[#6366F1] focus:outline-none"
          >
            <option value="">(None)</option>
            {importData.headers.map((h) => (
              <option key={h} value={h}>
                {h}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-white/10 pt-4">
        <label className="flex items-center gap-2 text-xs font-light text-[#A1A1AA]">
          <input
            type="checkbox"
            checked={excludeDuplicates}
            onChange={(e) => setExcludeDuplicates(e.target.checked)}
            className="h-4 w-4 accent-[#6366F1]"
          />
          Exclude case-insensitive duplicate email addresses automatically
        </label>

        <Button
          type="button"
          size="sm"
          disabled={!emailColumn || isApplying}
          onClick={() =>
            void onApplyMapping({
              emailColumn,
              nameColumn,
              companyColumn,
              designationColumn,
              excludeDuplicates,
            })
          }
        >
          {isApplying ? "Validating & Importing..." : "Validate & Import Recipients"}
        </Button>
      </div>

      {importData.sample_rows.length > 0 && (
        <div className="overflow-x-auto border border-white/10 bg-[#0A0A0A]">
          <table className="w-full text-left text-xs font-light text-[#A1A1AA]">
            <thead className="border-b border-white/10 bg-[#18181B] font-mono-light text-[11px] uppercase text-[#71717A]">
              <tr>
                {importData.headers.map((h) => (
                  <th key={h} className="px-3 py-2">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {importData.sample_rows.slice(0, 5).map((row, idx) => (
                <tr key={idx}>
                  {importData.headers.map((h) => (
                    <td key={h} className="px-3 py-2 whitespace-nowrap">
                      {row[h] || "—"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
