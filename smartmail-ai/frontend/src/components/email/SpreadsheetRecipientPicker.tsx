import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  CheckSquare,
  FileSpreadsheet,
  Search,
  Square,
  X,
} from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type {
  AiRecipientExtractData,
  ExcludedRecipientItem,
  ExtractedRecipientItem,
} from "@/types/aiAssistant.types";
import { validateEmailFormat } from "@/utils/validation";

type RecipientTab = "valid" | "duplicates" | "invalid";

interface SpreadsheetRecipientPickerProps {
  extractResult: AiRecipientExtractData | null;
  selectedEmails: string[];
  targetField: "to" | "bcc";
  totalUniqueCount: number;
  uploadError: string | null;
  onSelectedEmailsChange: (emails: string[]) => void;
  onTargetFieldChange: (target: "to" | "bcc") => void;
  onExtractResultChange?: (next: AiRecipientExtractData) => void;
  onClearFile: () => void;
}

function getExcludedKey(item: ExcludedRecipientItem, index: number): string {
  return `${item.sheet_name ?? "sheet"}-${item.row_number}-${item.raw_value}-${index}`;
}

export function SpreadsheetRecipientPicker({
  extractResult,
  selectedEmails,
  targetField,
  totalUniqueCount,
  uploadError,
  onSelectedEmailsChange,
  onTargetFieldChange,
  onExtractResultChange,
  onClearFile,
}: SpreadsheetRecipientPickerProps) {
  const [activeTab, setActiveTab] = useState<RecipientTab>("valid");
  const [searchQuery, setSearchQuery] = useState("");
  const [visibleLimit, setVisibleLimit] = useState(100);
  const [draftEdits, setDraftEdits] = useState<Record<string, string>>({});
  const [rowErrors, setRowErrors] = useState<Record<string, string>>({});
  const [actionNotice, setActionNotice] = useState<string | null>(null);
  const [localResult, setLocalResult] = useState<AiRecipientExtractData | null>(
    extractResult
  );

  const fileSignatureRef = useRef<string>("");

  useEffect(() => {
    setLocalResult(extractResult);
    const sig = extractResult
      ? `${extractResult.filename}:${extractResult.total_rows}`
      : "";
    if (sig !== fileSignatureRef.current) {
      fileSignatureRef.current = sig;
      setActiveTab("valid");
      setSearchQuery("");
      setDraftEdits({});
      setRowErrors({});
      setActionNotice(null);
      setVisibleLimit(100);
    }
  }, [extractResult]);

  useEffect(() => {
    setVisibleLimit(100);
  }, [activeTab, searchQuery]);

  const currentResult = onExtractResultChange ? extractResult : localResult;

  const commitResult = (next: AiRecipientExtractData) => {
    if (onExtractResultChange) {
      onExtractResultChange(next);
    } else {
      setLocalResult(next);
    }
  };

  const selectedSet = useMemo(() => new Set(selectedEmails), [selectedEmails]);

  const validEmailSet = useMemo(() => {
    if (!currentResult) return new Set<string>();
    return new Set(currentResult.recipients.map((r) => r.email.toLowerCase()));
  }, [currentResult]);

  const normalizedDuplicates = useMemo<ExcludedRecipientItem[]>(() => {
    if (!currentResult) return [];
    return currentResult.duplicates ?? [];
  }, [currentResult]);

  const normalizedInvalidItems = useMemo<ExcludedRecipientItem[]>(() => {
    if (!currentResult) return [];
    if (currentResult.invalid_items && currentResult.invalid_items.length > 0) {
      return currentResult.invalid_items;
    }
    if (currentResult.invalid_items) {
      return [];
    }
    // Fallback for older API responses or tests that only provide invalid_samples.
    return (currentResult.invalid_samples ?? []).map((sample, idx) => ({
      raw_value: sample,
      email: null,
      name: null,
      company: null,
      row_number: idx + 1,
      sheet_name: null,
      reason: "Invalid email format",
    }));
  }, [currentResult]);

  const filteredRecipients = useMemo(() => {
    if (!currentResult) return [];
    const query = searchQuery.trim().toLowerCase();
    if (!query) return currentResult.recipients;
    return currentResult.recipients.filter(
      (item) =>
        item.email.toLowerCase().includes(query) ||
        (item.name && item.name.toLowerCase().includes(query)) ||
        (item.company && item.company.toLowerCase().includes(query)) ||
        `row ${item.row_number}`.includes(query)
    );
  }, [currentResult, searchQuery]);

  const filteredDuplicates = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const withKeys = normalizedDuplicates.map((item, idx) => ({
      item,
      key: getExcludedKey(item, idx),
      idx,
    }));
    if (!query) return withKeys;
    return withKeys.filter(
      ({ item }) =>
        item.raw_value.toLowerCase().includes(query) ||
        (item.email && item.email.toLowerCase().includes(query)) ||
        (item.name && item.name.toLowerCase().includes(query)) ||
        (item.company && item.company.toLowerCase().includes(query)) ||
        item.reason.toLowerCase().includes(query) ||
        `row ${item.row_number}`.includes(query)
    );
  }, [normalizedDuplicates, searchQuery]);

  const filteredInvalidItems = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const withKeys = normalizedInvalidItems.map((item, idx) => ({
      item,
      key: getExcludedKey(item, idx),
      idx,
    }));
    if (!query) return withKeys;
    return withKeys.filter(
      ({ item }) =>
        item.raw_value.toLowerCase().includes(query) ||
        (item.name && item.name.toLowerCase().includes(query)) ||
        (item.company && item.company.toLowerCase().includes(query)) ||
        item.reason.toLowerCase().includes(query) ||
        `row ${item.row_number}`.includes(query)
    );
  }, [normalizedInvalidItems, searchQuery]);

  const toggleRecipient = (email: string) => {
    if (selectedSet.has(email)) {
      onSelectedEmailsChange(selectedEmails.filter((item) => item !== email));
    } else {
      onSelectedEmailsChange([...selectedEmails, email]);
    }
  };

  const handleSelectFiltered = () => {
    const merged = new Set(selectedEmails);
    for (const item of filteredRecipients) {
      merged.add(item.email);
    }
    onSelectedEmailsChange(Array.from(merged));
  };

  const handleClearSelection = () => {
    onSelectedEmailsChange([]);
  };

  const handlePromoteInvalid = (
    item: ExcludedRecipientItem,
    rowKey: string,
    itemIndex: number
  ) => {
    if (!currentResult) return;
    const candidateRaw = (draftEdits[rowKey] ?? item.raw_value).trim();
    const candidate = candidateRaw.toLowerCase();
    const err = validateEmailFormat(candidate);
    if (err) {
      setRowErrors((prev) => ({
        ...prev,
        [rowKey]: "Enter a valid email address (e.g. name@company.com) before moving to Valid.",
      }));
      return;
    }

    const alreadyValid = validEmailSet.has(candidate);
    const nextInvalidItems = normalizedInvalidItems.filter(
      (_, idx) => idx !== itemIndex
    );
    const nextRecipients: ExtractedRecipientItem[] = alreadyValid
      ? currentResult.recipients
      : [
          {
            email: candidate,
            name: item.name ?? null,
            company: item.company ?? null,
            row_number: item.row_number,
            sheet_name: item.sheet_name ?? null,
          },
          ...currentResult.recipients,
        ];

    const nextInvalidCount = Math.max(0, currentResult.invalid_count - 1);
    const nextDuplicateCount = alreadyValid
      ? currentResult.duplicate_count + 1
      : currentResult.duplicate_count;
    const nextDuplicates = alreadyValid
      ? [
          ...normalizedDuplicates,
          {
            ...item,
            raw_value: candidate,
            email: candidate,
            reason: "Already present in Valid list",
          },
        ]
      : normalizedDuplicates;

    commitResult({
      ...currentResult,
      recipients: nextRecipients,
      valid_count: nextRecipients.length,
      invalid_items: nextInvalidItems,
      invalid_count: nextInvalidCount,
      duplicates: nextDuplicates,
      duplicate_count: nextDuplicateCount,
    });

    if (!selectedSet.has(candidate)) {
      onSelectedEmailsChange([...selectedEmails, candidate]);
    }

    setRowErrors((prev) => {
      const copy = { ...prev };
      delete copy[rowKey];
      return copy;
    });
    setDraftEdits((prev) => {
      const copy = { ...prev };
      delete copy[rowKey];
      return copy;
    });
    setActionNotice(
      alreadyValid
        ? `"${candidate}" is already in Valid and is now selected.`
        : `Moved "${candidate}" to Valid and selected it.`
    );
  };

  const handlePromoteDuplicate = (
    item: ExcludedRecipientItem,
    rowKey: string,
    itemIndex: number
  ) => {
    if (!currentResult) return;
    const candidateRaw = (
      draftEdits[rowKey] ?? item.email ?? item.raw_value
    ).trim();
    const candidate = candidateRaw.toLowerCase();
    const err = validateEmailFormat(candidate);
    if (err) {
      setRowErrors((prev) => ({
        ...prev,
        [rowKey]: "Enter a valid email address before moving to Valid.",
      }));
      return;
    }

    const alreadyValid = validEmailSet.has(candidate);
    const nextDuplicates = normalizedDuplicates.filter(
      (_, idx) => idx !== itemIndex
    );
    const nextRecipients: ExtractedRecipientItem[] = alreadyValid
      ? currentResult.recipients
      : [
          {
            email: candidate,
            name: item.name ?? null,
            company: item.company ?? null,
            row_number: item.row_number,
            sheet_name: item.sheet_name ?? null,
          },
          ...currentResult.recipients,
        ];

    commitResult({
      ...currentResult,
      recipients: nextRecipients,
      valid_count: nextRecipients.length,
      duplicates: nextDuplicates,
      duplicate_count: Math.max(0, currentResult.duplicate_count - 1),
    });

    if (!selectedSet.has(candidate)) {
      onSelectedEmailsChange([...selectedEmails, candidate]);
    }

    setRowErrors((prev) => {
      const copy = { ...prev };
      delete copy[rowKey];
      return copy;
    });
    setDraftEdits((prev) => {
      const copy = { ...prev };
      delete copy[rowKey];
      return copy;
    });
    setActionNotice(
      alreadyValid
        ? `"${candidate}" is kept in Valid (selected once so it won't receive duplicate emails).`
        : `Moved "${candidate}" to Valid and selected it.`
    );
  };

  if (!uploadError && !currentResult) {
    return null;
  }

  return (
    <div className="space-y-3">
      {uploadError && (
        <Alert variant="error" className="text-sm">
          {uploadError}
        </Alert>
      )}

      {currentResult && (
        <div className="space-y-3 border border-white/15 bg-[#0A0A0A] p-3 sm:p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 text-sm text-white">
              <FileSpreadsheet className="h-4 w-4 text-[#6366F1]" />
              <span className="font-medium">{currentResult.filename}</span>
              <div
                role="tablist"
                aria-label="Extracted email categories"
                className="flex flex-wrap items-center gap-1.5"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "valid"}
                  onClick={() => {
                    setActiveTab("valid");
                    setActionNotice(null);
                  }}
                  className={`cursor-pointer transition-all ${
                    activeTab === "valid"
                      ? "ring-1 ring-emerald-400"
                      : "opacity-75 hover:opacity-100"
                  }`}
                >
                  <Badge variant="ok">{currentResult.valid_count} valid</Badge>
                </button>
                {currentResult.duplicate_count > 0 && (
                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeTab === "duplicates"}
                    onClick={() => {
                      setActiveTab("duplicates");
                      setActionNotice(null);
                    }}
                    className={`cursor-pointer transition-all ${
                      activeTab === "duplicates"
                        ? "ring-1 ring-[#6366F1]"
                        : "opacity-80 hover:opacity-100"
                    }`}
                  >
                    <Badge variant="neutral">
                      {currentResult.duplicate_count} duplicates
                    </Badge>
                  </button>
                )}
                {currentResult.invalid_count > 0 && (
                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeTab === "invalid"}
                    onClick={() => {
                      setActiveTab("invalid");
                      setActionNotice(null);
                    }}
                    className={`cursor-pointer transition-all ${
                      activeTab === "invalid"
                        ? "ring-1 ring-red-400"
                        : "opacity-85 hover:opacity-100"
                    }`}
                  >
                    <Badge variant="error">
                      {currentResult.invalid_count} invalid
                    </Badge>
                  </button>
                )}
              </div>
            </div>

            <div className="flex items-center gap-2">
              <label
                htmlFor="sheet-recipient-target"
                className="text-xs text-[#A1A1AA]"
              >
                Send selected as:
              </label>
              <select
                id="sheet-recipient-target"
                value={targetField}
                onChange={(e) =>
                  onTargetFieldChange(e.target.value as "to" | "bcc")
                }
                className="h-8 border border-white/15 bg-[#0F0F11] px-2 text-xs text-white focus:border-[#6366F1] focus:outline-none"
              >
                <option value="to">To</option>
                <option value="bcc">BCC (Private)</option>
              </select>
              <button
                type="button"
                aria-label="Clear uploaded file"
                onClick={onClearFile}
                className="text-[#A1A1AA] hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {actionNotice && (
            <Alert variant="success" className="text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                  {actionNotice}
                </span>
                <button
                  type="button"
                  aria-label="Dismiss notice"
                  onClick={() => setActionNotice(null)}
                  className="text-current opacity-70 hover:opacity-100"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            </Alert>
          )}

          {/* VALID TAB */}
          {activeTab === "valid" && (
            <>
              {currentResult.recipients.length === 0 ? (
                <Alert variant="info" className="text-sm">
                  No valid email addresses were found in this file. Click the{" "}
                  <button
                    type="button"
                    className="font-medium underline"
                    onClick={() => setActiveTab("invalid")}
                  >
                    invalid
                  </button>{" "}
                  tab to review and move valid emails.
                </Alert>
              ) : (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="relative flex-1 min-w-[180px]">
                      <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#A1A1AA]" />
                      <input
                        type="text"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        placeholder="Filter extracted emails..."
                        className="h-9 w-full border border-white/15 bg-[#0F0F11] pl-8 pr-3 text-sm font-normal text-white placeholder:text-white/30 focus:border-[#6366F1] focus:outline-none"
                      />
                    </div>
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={handleSelectFiltered}
                      >
                        <CheckSquare className="h-3.5 w-3.5" />
                        Select All ({filteredRecipients.length})
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={handleClearSelection}
                      >
                        <Square className="h-3.5 w-3.5" />
                        Clear
                      </Button>
                    </div>
                  </div>

                  <div className="max-h-56 overflow-y-auto divide-y divide-white/[0.06] border border-white/10 bg-[#0F0F11]">
                    {filteredRecipients.slice(0, visibleLimit).map((item) => {
                      const checked = selectedSet.has(item.email);
                      return (
                        <label
                          key={item.email}
                          className="flex cursor-pointer items-center justify-between gap-3 px-3 py-2 text-sm hover:bg-white/[0.03]"
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => toggleRecipient(item.email)}
                              className="h-4 w-4 accent-[#6366F1]"
                            />
                            <span className="truncate font-mono-light text-white">
                              {item.email}
                            </span>
                          </div>
                          <span className="truncate text-xs text-[#A1A1AA]">
                            {[item.name, item.company].filter(Boolean).join(" • ") ||
                              `Row ${item.row_number}`}
                          </span>
                        </label>
                      );
                    })}
                    {filteredRecipients.length > visibleLimit && (
                      <div className="flex items-center justify-between gap-2 bg-[#0A0A0A] px-3 py-2 text-xs text-[#A1A1AA]">
                        <span>
                          Showing {visibleLimit} of{" "}
                          {filteredRecipients.length.toLocaleString()} recipients
                        </span>
                        <button
                          type="button"
                          onClick={() => setVisibleLimit((prev) => prev + 200)}
                          className="font-medium text-[#6366F1] hover:underline"
                        >
                          Show 200 more
                        </button>
                      </div>
                    )}
                  </div>

                  {totalUniqueCount > 10 && (
                    <Alert variant="info" className="text-sm">
                      {totalUniqueCount.toLocaleString()} recipients selected — will be dispatched sequentially in{" "}
                      {Math.ceil(totalUniqueCount / 10).toLocaleString()} chunks of 10 recipients.
                    </Alert>
                  )}
                </>
              )}
            </>
          )}

          {/* DUPLICATES TAB */}
          {activeTab === "duplicates" && (
            <div className="space-y-3">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#A1A1AA]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter duplicate emails, name, company, or row..."
                  className="h-9 w-full border border-white/15 bg-[#0F0F11] pl-8 pr-3 text-sm font-normal text-white placeholder:text-white/30 focus:border-[#6366F1] focus:outline-none"
                />
              </div>

              <p className="text-xs text-[#A1A1AA]">
                These addresses appeared more than once in the file. Keep them here to avoid sending twice, or edit an address and click <span className="text-white">Move to Valid</span>.
              </p>

              {filteredDuplicates.length === 0 ? (
                <Alert variant="info" className="text-xs">
                  {normalizedDuplicates.length === 0
                    ? "No duplicate entries remaining."
                    : "No duplicate entries match your search."}
                </Alert>
              ) : (
                <div className="max-h-64 overflow-y-auto divide-y divide-white/[0.06] border border-white/10 bg-[#0F0F11]">
                  {filteredDuplicates.slice(0, visibleLimit).map(({ item, key, idx }) => {
                    const editedValue = draftEdits[key] ?? item.email ?? item.raw_value;
                    const rowError = rowErrors[key];
                    const alreadyInValid = validEmailSet.has(editedValue.trim().toLowerCase());
                    return (
                      <div key={key} className="space-y-2 px-3 py-2.5 text-sm">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex min-w-0 flex-1 items-center gap-2">
                            <input
                              type="text"
                              spellCheck={false}
                              aria-label={`Edit duplicate email from row ${item.row_number}`}
                              value={editedValue}
                              onChange={(e) => {
                                setDraftEdits((prev) => ({
                                  ...prev,
                                  [key]: e.target.value,
                                }));
                                if (rowError) {
                                  setRowErrors((prev) => {
                                    const copy = { ...prev };
                                    delete copy[key];
                                    return copy;
                                  });
                                }
                              }}
                              className="h-8 w-full min-w-0 border border-white/15 bg-[#0A0A0A] px-2.5 font-mono-light text-xs text-white focus:border-[#6366F1] focus:outline-none sm:min-w-[200px] sm:flex-1"
                            />
                            {alreadyInValid && (
                              <Badge variant="ok">In Valid</Badge>
                            )}
                          </div>
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => handlePromoteDuplicate(item, key, idx)}
                          >
                            <ArrowRight className="h-3.5 w-3.5" />
                            Move to Valid
                          </Button>
                        </div>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-[#A1A1AA]">
                          <span>
                            Row {item.row_number}
                            {item.sheet_name ? ` (${item.sheet_name})` : ""}
                          </span>
                          {(item.name || item.company) && (
                            <span>
                              {[item.name, item.company].filter(Boolean).join(" • ")}
                            </span>
                          )}
                          <span className="text-[#D4D4D8]">{item.reason}</span>
                        </div>
                        {rowError && (
                          <p className="text-[11px] text-red-400">{rowError}</p>
                        )}
                      </div>
                    );
                  })}
                  {filteredDuplicates.length > visibleLimit && (
                    <div className="flex items-center justify-between gap-2 bg-[#0A0A0A] px-3 py-2 text-xs text-[#A1A1AA]">
                      <span>
                        Showing {visibleLimit} of{" "}
                        {filteredDuplicates.length.toLocaleString()} duplicates
                      </span>
                      <button
                        type="button"
                        onClick={() => setVisibleLimit((prev) => prev + 200)}
                        className="font-medium text-[#6366F1] hover:underline"
                      >
                        Show 200 more
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* INVALID TAB */}
          {activeTab === "invalid" && (
            <div className="space-y-3">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#A1A1AA]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter invalid values, name, company, reason, or row..."
                  className="h-9 w-full border border-white/15 bg-[#0F0F11] pl-8 pr-3 text-sm font-normal text-white placeholder:text-white/30 focus:border-[#6366F1] focus:outline-none"
                />
              </div>

              <p className="text-xs text-[#A1A1AA]">
                Review values flagged as invalid. Leave truly invalid entries here, or edit/fix an email address and click <span className="text-white">Move to Valid</span>.
              </p>

              {filteredInvalidItems.length === 0 ? (
                <Alert variant="info" className="text-xs">
                  {normalizedInvalidItems.length === 0
                    ? "No invalid entries remaining."
                    : "No invalid entries match your search."}
                </Alert>
              ) : (
                <div className="max-h-64 overflow-y-auto divide-y divide-white/[0.06] border border-white/10 bg-[#0F0F11]">
                  {filteredInvalidItems.slice(0, visibleLimit).map(({ item, key, idx }) => {
                    const editedValue = draftEdits[key] ?? item.raw_value;
                    const rowError = rowErrors[key];
                    return (
                      <div key={key} className="space-y-2 px-3 py-2.5 text-sm">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <input
                            type="text"
                            spellCheck={false}
                            aria-label={`Edit invalid email from row ${item.row_number}`}
                            value={editedValue}
                            onChange={(e) => {
                              setDraftEdits((prev) => ({
                                ...prev,
                                [key]: e.target.value,
                              }));
                              if (rowError) {
                                setRowErrors((prev) => {
                                  const copy = { ...prev };
                                  delete copy[key];
                                  return copy;
                                });
                              }
                            }}
                            className="h-8 w-full min-w-0 border border-white/15 bg-[#0A0A0A] px-2.5 font-mono-light text-xs text-white focus:border-[#6366F1] focus:outline-none sm:min-w-[200px] sm:flex-1"
                          />
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => handlePromoteInvalid(item, key, idx)}
                          >
                            <ArrowRight className="h-3.5 w-3.5" />
                            Move to Valid
                          </Button>
                        </div>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-[#A1A1AA]">
                          <span>
                            Row {item.row_number}
                            {item.sheet_name ? ` (${item.sheet_name})` : ""}
                          </span>
                          {(item.name || item.company) && (
                            <span>
                              {[item.name, item.company].filter(Boolean).join(" • ")}
                            </span>
                          )}
                          <span className="text-red-400">{item.reason}</span>
                        </div>
                        {rowError && (
                          <p className="text-[11px] text-red-400">{rowError}</p>
                        )}
                      </div>
                    );
                  })}
                  {filteredInvalidItems.length > visibleLimit && (
                    <div className="flex items-center justify-between gap-2 bg-[#0A0A0A] px-3 py-2 text-xs text-[#A1A1AA]">
                      <span>
                        Showing {visibleLimit} of{" "}
                        {filteredInvalidItems.length.toLocaleString()} invalid entries
                      </span>
                      <button
                        type="button"
                        onClick={() => setVisibleLimit((prev) => prev + 200)}
                        className="font-medium text-[#6366F1] hover:underline"
                      >
                        Show 200 more
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export interface RecipientBatch {
  to: string[];
  cc: string[];
  bcc: string[];
}

/** Split combined recipients into provider-safe batches of at most `batchSize` (50). */
export function buildRecipientBatches(
  to: string[],
  cc: string[],
  bcc: string[],
  batchSize = 50
): RecipientBatch[] {
  const tagged: Array<{ field: "to" | "cc" | "bcc"; email: string }> = [
    ...to.map((email) => ({ field: "to" as const, email })),
    ...cc.map((email) => ({ field: "cc" as const, email })),
    ...bcc.map((email) => ({ field: "bcc" as const, email })),
  ];
  if (tagged.length === 0) return [];
  const batches: RecipientBatch[] = [];
  for (let i = 0; i < tagged.length; i += batchSize) {
    const slice = tagged.slice(i, i + batchSize);
    batches.push({
      to: slice.filter((item) => item.field === "to").map((item) => item.email),
      cc: slice.filter((item) => item.field === "cc").map((item) => item.email),
      bcc: slice.filter((item) => item.field === "bcc").map((item) => item.email),
    });
  }
  return batches;
}
