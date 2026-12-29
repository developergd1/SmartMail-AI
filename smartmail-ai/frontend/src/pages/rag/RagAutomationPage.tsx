import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Database,
  Send,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";

import { DatasetAnalysis } from "@/components/rag/DatasetAnalysis";
import { DatasetPreview } from "@/components/rag/DatasetPreview";
import { DatasetUploader } from "@/components/rag/DatasetUploader";
import { EnrichmentPanel } from "@/components/rag/EnrichmentPanel";
import { RetrievalResults } from "@/components/rag/RetrievalResults";
import { SourceReferences } from "@/components/rag/SourceReferences";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAiAssistant } from "@/contexts/AiAssistantContext";
import { listEnrichments } from "@/services/enrichment.service";
import {
  deleteKnowledgeSource,
  listKnowledgeSources,
  listRagDatasetRecipients,
  listRagDatasets,
  retrieveKnowledge,
  sendRagAssistantChat,
  uploadKnowledgeDocument,
} from "@/services/rag.service";
import type {
  DatasetRecipientPage,
  EnrichmentRecordItem,
  KnowledgeSourceItem,
  RagAssistantChatData,
  RagRetrieveResponseData,
  UploadedDatasetItem,
} from "@/types/rag.types";

export function RagAutomationPage() {
  const navigate = useNavigate();
  const { applyDraftToCompose } = useAiAssistant();
  const kbInputRef = useRef<HTMLInputElement | null>(null);

  const [datasets, setDatasets] = useState<UploadedDatasetItem[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>("");
  const [recipientPage, setRecipientPage] = useState<DatasetRecipientPage | null>(null);
  const [filterIndustry, setFilterIndustry] = useState("");
  const [filterDesignation, setFilterDesignation] = useState("");
  const [filterLocation, setFilterLocation] = useState("");

  const [sources, setSources] = useState<KnowledgeSourceItem[]>([]);
  const [kbQuery, setKbQuery] = useState("");
  const [kbResults, setKbResults] = useState<RagRetrieveResponseData | null>(null);
  const [kbBusy, setKbBusy] = useState(false);

  const [enrichments, setEnrichments] = useState<EnrichmentRecordItem[]>([]);

  const [chatInput, setChatInput] = useState("");
  const [includeResearch, setIncludeResearch] = useState(false);
  const [generateTemplate, setGenerateTemplate] = useState(false);
  const [chatBusy, setChatBusy] = useState(false);
  const [chatResponse, setChatResponse] = useState<RagAssistantChatData | null>(null);

  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const activeDataset = datasets.find((d) => d.id === selectedDatasetId) ?? null;

  const loadInitial = useCallback(async () => {
    try {
      const [dsRes, srcRes, enrRes] = await Promise.all([
        listRagDatasets(),
        listKnowledgeSources(),
        listEnrichments(),
      ]);
      setDatasets(dsRes.data);
      if (dsRes.data.length > 0 && !selectedDatasetId) {
        setSelectedDatasetId(dsRes.data[0].id);
      }
      setSources(srcRes.data);
      setEnrichments(enrRes.data);
    } catch {
      // Non-fatal on initial load
    }
  }, [selectedDatasetId]);

  useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  const loadRecipients = useCallback(
    async (page = 1) => {
      if (!selectedDatasetId) {
        setRecipientPage(null);
        return;
      }
      try {
        const res = await listRagDatasetRecipients(selectedDatasetId, {
          page,
          limit: 10,
          industry: filterIndustry || undefined,
          designation: filterDesignation || undefined,
          location: filterLocation || undefined,
        });
        setRecipientPage(res.data);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load recipients.");
      }
    },
    [selectedDatasetId, filterIndustry, filterDesignation, filterLocation]
  );

  useEffect(() => {
    void loadRecipients(1);
  }, [loadRecipients]);

  const handleUploadKb = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    setNotice(null);
    setKbBusy(true);
    try {
      const res = await uploadKnowledgeDocument(file);
      setNotice(res.message);
      const srcRes = await listKnowledgeSources();
      setSources(srcRes.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Knowledge upload failed.");
    } finally {
      setKbBusy(false);
    }
  };

  const handleDeleteSource = async (docId: string) => {
    try {
      await deleteKnowledgeSource(docId);
      setSources((prev) => prev.filter((s) => s.document_id !== docId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove knowledge source.");
    }
  };

  const handleSearchKb = async () => {
    if (!kbQuery.trim()) return;
    setError(null);
    setKbBusy(true);
    try {
      const res = await retrieveKnowledge({
        query: kbQuery.trim(),
        mode: "hybrid",
        top_k: 5,
      });
      setKbResults(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retrieval failed.");
    } finally {
      setKbBusy(false);
    }
  };

  const handleAskAssistant = async () => {
    if (!chatInput.trim()) return;
    setError(null);
    setNotice(null);
    setChatBusy(true);
    try {
      const res = await sendRagAssistantChat({
        message: chatInput.trim(),
        dataset_id: selectedDatasetId || null,
        include_web_research: includeResearch,
        generate_email_template: generateTemplate,
      });
      setChatResponse(res.data);
      if (res.data.enrichment_results.length > 0) {
        setEnrichments(res.data.enrichment_results);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "RAG assistant request failed.");
    } finally {
      setChatBusy(false);
    }
  };

  const handleOpenInCompose = () => {
    if (!chatResponse?.email_template) return;
    const aiDraft = {
      subject: chatResponse.email_template.subject_template,
      body: chatResponse.email_template.body_template,
      body_type: chatResponse.email_template.body_format,
    };
    try {
      window.sessionStorage.setItem(
        "smartmail_ai_draft",
        JSON.stringify(aiDraft)
      );
    } catch {
      // Non-fatal if sessionStorage is unavailable.
    }
    applyDraftToCompose(aiDraft);
    navigate("/compose", { state: { aiDraft } });
  };

  return (
    <div className="space-y-6">
      <div className="border border-white/10 bg-[#0F0F11] p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="flex items-center gap-2 text-2xl font-light tracking-tight text-white">
              <Sparkles className="h-5 w-5 text-[#6366F1]" />
              RAG Email Automation
            </h1>
            <p className="mt-1 text-xs font-light text-[#A1A1AA]">
              Upload Excel/CSV datasets and knowledge documents, analyze with exact MongoDB queries, enrich public company facts, and open generated drafts in Compose Email.
            </p>
          </div>
          <Badge variant="accent">WORKSPACE ISOLATED</Badge>
        </div>
      </div>

      {error && (
        <Alert variant="error" className="text-xs">
          {error}
        </Alert>
      )}
      {notice && (
        <Alert variant="success" className="text-xs">
          {notice}
        </Alert>
      )}

      {/* Step 1: Dataset Upload & Structured Analysis */}
      <section className="space-y-4">
        <DatasetUploader
          onUploaded={(ds) => {
            setDatasets((prev) => [ds, ...prev.filter((i) => i.id !== ds.id)]);
            setSelectedDatasetId(ds.id);
            setNotice(`Analyzed ${ds.stats.total_rows} rows from ${ds.filename}.`);
          }}
        />

        {datasets.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono-light text-[10px] uppercase text-[#71717A]">
              Active Dataset:
            </span>
            <select
              aria-label="Select active dataset"
              value={selectedDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
              className="h-9 border border-white/10 bg-[#0A0A0A] px-3 text-xs text-white"
            >
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.filename} ({d.stats.valid_rows} valid)
                </option>
              ))}
            </select>
            <Input
              placeholder="Filter industry..."
              value={filterIndustry}
              onChange={(e) => setFilterIndustry(e.target.value)}
              className="h-9 w-36 text-xs"
            />
            <Input
              placeholder="Filter designation..."
              value={filterDesignation}
              onChange={(e) => setFilterDesignation(e.target.value)}
              className="h-9 w-40 text-xs"
            />
            <Input
              placeholder="Filter location..."
              value={filterLocation}
              onChange={(e) => setFilterLocation(e.target.value)}
              className="h-9 w-36 text-xs"
            />
          </div>
        )}

        {activeDataset && <DatasetAnalysis dataset={activeDataset} />}
        {activeDataset && (
          <DatasetPreview
            pageData={recipientPage}
            onPageChange={(p) => void loadRecipients(p)}
          />
        )}
      </section>

      {/* Step 2: Knowledge Base & Hybrid Retrieval */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="border border-white/10 bg-[#0F0F11] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-medium text-white">
              <Database className="h-4 w-4 text-[#6366F1]" />
              Knowledge Base & Vector Store
            </h2>
            <div>
              <input
                ref={kbInputRef}
                type="file"
                accept=".txt,.md,.csv,.xlsx,.xls,.docx,.pdf"
                aria-label="Upload knowledge document"
                className="hidden"
                onChange={(e) => {
                  void handleUploadKb(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={kbBusy}
                onClick={() => kbInputRef.current?.click()}
              >
                <Upload className="h-3.5 w-3.5" />
                Index Document
              </Button>
            </div>
          </div>

          {sources.length === 0 ? (
            <p className="text-xs text-[#71717A]">
              No knowledge documents indexed yet. Upload TXT, MD, DOCX, PDF, CSV, or XLSX files.
            </p>
          ) : (
            <ul className="divide-y divide-white/[0.06] border border-white/10 bg-[#0A0A0A]">
              {sources.map((src) => (
                <li
                  key={src.document_id}
                  className="flex items-center justify-between gap-2 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="truncate text-white">{src.source_filename}</p>
                    <p className="text-[10px] text-[#71717A]">
                      {src.chunk_count} chunk(s) • {src.embedding_model}
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-label={`Delete source ${src.source_filename}`}
                    onClick={() => void handleDeleteSource(src.document_id)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                  </Button>
                </li>
              ))}
            </ul>
          )}

          <div className="flex gap-2">
            <Input
              placeholder="Search knowledge base (hybrid semantic + keyword)..."
              value={kbQuery}
              onChange={(e) => setKbQuery(e.target.value)}
            />
            <Button
              type="button"
              variant="outline"
              disabled={kbBusy || !kbQuery.trim()}
              onClick={() => void handleSearchKb()}
            >
              Retrieve
            </Button>
          </div>
          {kbResults && (
            <RetrievalResults
              results={kbResults.results}
              backend={kbResults.vector_backend}
            />
          )}
        </div>

        {/* Step 3: Public Web Research & Enrichment */}
        <EnrichmentPanel
          datasetId={selectedDatasetId || null}
          enrichments={enrichments}
          onEnriched={(items) => setEnrichments(items)}
        />
      </section>

      {/* Step 4: RAG AI Assistant & Draft Campaign Bridge */}
      <section className="border border-white/10 bg-[#0F0F11] p-5 space-y-4">
        <h2 className="text-sm font-medium text-white">
          RAG-Powered AI Assistant
        </h2>
        <p className="text-xs font-light text-[#A1A1AA]">
          Ask exact dataset questions, retrieve company knowledge, or generate a reusable personalized email template. Emails are never sent automatically without your confirmation.
        </p>

        <textarea
          rows={3}
          aria-label="RAG Assistant prompt"
          value={chatInput}
          onChange={(e) => setChatInput(e.target.value)}
          placeholder="e.g. How many HR Managers are in the dataset? Or: Create a professional email introducing our recruitment services to HR managers."
          className="w-full border border-white/10 bg-[#0A0A0A] p-3 text-xs font-light text-white focus:border-[#6366F1] focus:outline-none"
        />

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-4 text-xs text-[#D4D4D8]">
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={generateTemplate}
                onChange={(e) => setGenerateTemplate(e.target.checked)}
                className="accent-[#6366F1]"
              />
              Generate email template
            </label>
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={includeResearch}
                onChange={(e) => setIncludeResearch(e.target.checked)}
                className="accent-[#6366F1]"
              />
              Include public company research
            </label>
          </div>
          <Button
            type="button"
            disabled={chatBusy || !chatInput.trim()}
            onClick={() => void handleAskAssistant()}
          >
            <Sparkles className="h-3.5 w-3.5" />
            {chatBusy ? "Processing..." : "Ask RAG Assistant"}
          </Button>
        </div>

        {chatResponse && (
          <div className="border border-[#6366F1]/40 bg-[#0A0A0A] p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="accent">INTENT: {chatResponse.intent}</Badge>
              {chatResponse.tools_used.map((tool) => (
                <Badge key={tool} variant="neutral">
                  Tool: {tool}
                </Badge>
              ))}
              {chatResponse.model && (
                <Badge variant="neutral">{chatResponse.model}</Badge>
              )}
            </div>

            <p className="whitespace-pre-wrap text-sm font-light text-white">
              {chatResponse.answer}
            </p>

            {chatResponse.email_template && (
              <div className="space-y-2 border border-white/10 bg-[#0F0F11] p-3">
                <p className="text-xs font-medium text-white">
                  Subject Template: {chatResponse.email_template.subject_template}
                </p>
                <pre className="whitespace-pre-wrap text-xs text-[#D4D4D8]">
                  {chatResponse.email_template.body_template}
                </pre>
                <div className="pt-2">
                  <Button
                    type="button"
                    size="sm"
                    onClick={handleOpenInCompose}
                  >
                    <Send className="h-3.5 w-3.5" />
                    Open in Compose Email
                  </Button>
                </div>
              </div>
            )}

            <SourceReferences sources={chatResponse.retrieved_sources} />
          </div>
        )}
      </section>
    </div>
  );
}
