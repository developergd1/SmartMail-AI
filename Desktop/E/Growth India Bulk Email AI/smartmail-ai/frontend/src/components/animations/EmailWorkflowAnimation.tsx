import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import {
  ArrowRight,
  Check,
  FileSpreadsheet,
  FileText,
  Mail,
  Pause,
  Play,
  Presentation,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import {
  WORKFLOW_STAGES,
  WORKFLOW_STAGE_CONTENT,
} from "@/constants/landingAnimations";
import { useInView } from "@/hooks/useInView";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { cn } from "@/utils/cn";

const SUBSTEP_DELAYS_MS = [550, 750, 850] as const;

function StagePromptDraft({ subStep, reducedMotion }: { subStep: number; reducedMotion: boolean }) {
  const { promptDraft } = WORKFLOW_STAGE_CONTENT;
  const showPrompt = subStep >= 0;
  const isProcessing = subStep === 1;
  const showDraftLine1 = subStep >= 2;
  const showDraftLine2 = subStep >= 3;
  const isDone = subStep >= 3;

  return (
    <div className="grid h-full grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Left: User Prompt */}
      <div className="flex flex-col justify-between border border-white/10 bg-[#0A0A0A] p-4 lg:col-span-5">
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono-light text-[10px] uppercase tracking-[0.18em] text-[#71717A]">
              USER PROMPT
            </span>
            <Sparkles className="h-3.5 w-3.5 text-[#6366F1]" aria-hidden="true" />
          </div>
          <p
            className={cn(
              "mt-3 text-sm font-light leading-relaxed text-white transition-opacity duration-500",
              showPrompt ? "opacity-100" : "opacity-0"
            )}
          >
            &ldquo;{promptDraft.prompt}&rdquo;
          </p>
        </div>

        <div className="mt-4 flex items-center justify-between border-t border-white/[0.06] pt-3">
          <div className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className={cn(
                "h-2 w-2 transition-colors duration-300",
                isProcessing || isDone ? "bg-[#6366F1]" : "bg-white/25"
              )}
            />
            <span className="font-mono-light text-[10px] uppercase tracking-[0.14em] text-[#A1A1AA]">
              {isDone
                ? promptDraft.completeLabel
                : isProcessing
                  ? promptDraft.processingLabel
                  : "Input received"}
            </span>
          </div>
          {isDone && (
            <Check className="h-3.5 w-3.5 text-[#6366F1]" aria-hidden="true" />
          )}
        </div>
      </div>

      {/* Right: Generated AI Draft */}
      <div
        className={cn(
          "flex flex-col justify-between border p-4 transition-colors duration-300 lg:col-span-7",
          isDone
            ? "border-[#6366F1]/40 bg-[#0A0A0A]"
            : "border-white/10 bg-[#0A0A0A]"
        )}
      >
        <div>
          <div className="flex items-center justify-between gap-2 border-b border-white/[0.06] pb-2.5">
            <span className="font-mono-light text-[10px] uppercase tracking-[0.18em] text-[#6366F1]">
              AI DRAFT
            </span>
            <span className="font-mono-light text-[10px] uppercase tracking-[0.14em] text-[#71717A]">
              {isDone ? "COMPLETE" : isProcessing ? "GENERATING" : "QUEUED"}
            </span>
          </div>

          <div className="mt-3 space-y-2.5">
            <p
              className={cn(
                "text-sm font-normal text-white transition-all duration-500",
                showDraftLine1
                  ? "translate-y-0 opacity-100"
                  : "translate-y-1 opacity-0"
              )}
            >
              {promptDraft.draftLines[0]}
              {subStep === 2 && !reducedMotion && (
                <span
                  aria-hidden="true"
                  className="anim-caret ml-1 inline-block h-3.5 w-[2px] align-middle bg-[#6366F1]"
                />
              )}
            </p>
            <p
              className={cn(
                "text-sm font-light leading-relaxed text-[#A1A1AA] transition-all duration-500",
                showDraftLine2
                  ? "translate-y-0 opacity-100"
                  : "translate-y-1 opacity-0"
              )}
            >
              {promptDraft.draftLines[1]}
            </p>
          </div>
        </div>

        <div className="mt-4 flex items-center justify-between border-t border-white/[0.06] pt-3">
          <span className="font-mono-light text-[10px] uppercase tracking-[0.14em] text-[#71717A]">
            ILLUSTRATIVE DRAFT OUTPUT
          </span>
          <span
            className={cn(
              "inline-flex items-center gap-1.5 font-mono-light text-[10px] uppercase tracking-[0.14em] transition-opacity duration-300",
              isDone ? "opacity-100 text-[#6366F1]" : "opacity-0"
            )}
          >
            <Check className="h-3 w-3" aria-hidden="true" />
            READY FOR REFINEMENT
          </span>
        </div>
      </div>
    </div>
  );
}

function StageAiRefinement({ subStep }: { subStep: number }) {
  const { aiRefinement } = WORKFLOW_STAGE_CONTENT;
  const activeMetricsCount = Math.min(subStep, aiRefinement.metrics.length);
  const showRefined = subStep >= 2;
  const isDone = subStep >= 3;

  return (
    <div className="grid h-full grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Left: Refinement checks */}
      <div className="flex flex-col justify-between border border-white/10 bg-[#0A0A0A] p-4 lg:col-span-5">
        <div>
          <span className="font-mono-light text-[10px] uppercase tracking-[0.18em] text-[#6366F1]">
            REFINING EMAIL
          </span>
          <div className="mt-3 space-y-2">
            {aiRefinement.metrics.map((metric, idx) => {
              const active = idx < activeMetricsCount || isDone;
              return (
                <div
                  key={metric.label}
                  className={cn(
                    "flex items-center justify-between border px-3 py-2 transition-colors duration-300",
                    active
                      ? "border-[#6366F1]/45 bg-[#18181B]"
                      : "border-white/[0.06] bg-[#0F0F11]"
                  )}
                >
                  <span className="font-mono-light text-[11px] uppercase tracking-[0.12em] text-[#A1A1AA]">
                    {metric.label}
                  </span>
                  <span
                    className={cn(
                      "inline-flex items-center gap-1.5 font-mono-light text-[11px] transition-colors duration-300",
                      active ? "text-white" : "text-[#71717A]"
                    )}
                  >
                    {active && (
                      <Check
                        className="h-3 w-3 text-[#6366F1]"
                        aria-hidden="true"
                      />
                    )}
                    {metric.value}
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        <div className="mt-3 flex items-center justify-between border-t border-white/[0.06] pt-2.5">
          <span className="font-mono-light text-[10px] uppercase tracking-[0.14em] text-[#71717A]">
            {isDone ? aiRefinement.completeLabel : "Evaluating draft..."}
          </span>
          {isDone && (
            <Check className="h-3.5 w-3.5 text-[#6366F1]" aria-hidden="true" />
          )}
        </div>
      </div>

      {/* Right: Original vs Refined */}
      <div className="flex flex-col justify-between gap-3 border border-white/10 bg-[#0A0A0A] p-4 lg:col-span-7">
        <div className="border border-white/[0.06] bg-[#0F0F11] p-3">
          <span className="font-mono-light text-[9px] uppercase tracking-[0.16em] text-[#71717A]">
            ORIGINAL DRAFT
          </span>
          <p className="mt-1.5 text-xs font-light leading-relaxed text-[#71717A]">
            {aiRefinement.originalText}
          </p>
        </div>

        <div
          className={cn(
            "border p-3 transition-all duration-500",
            showRefined
              ? "border-[#6366F1]/45 bg-[#18181B]/75 opacity-100"
              : "border-white/[0.06] bg-[#0F0F11] opacity-40"
          )}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono-light text-[9px] uppercase tracking-[0.16em] text-[#6366F1]">
              REFINED VERSION
            </span>
            {isDone && (
              <span className="inline-flex items-center gap-1 font-mono-light text-[9px] uppercase tracking-[0.14em] text-white">
                <Check className="h-3 w-3 text-[#6366F1]" aria-hidden="true" />
                POLISHED
              </span>
            )}
          </div>
          <p className="mt-1.5 text-sm font-light leading-relaxed text-white">
            {aiRefinement.refinedText}
          </p>
        </div>
      </div>
    </div>
  );
}

function getFileIcon(type: string) {
  switch (type) {
    case "XLSX":
      return FileSpreadsheet;
    case "PPTX":
      return Presentation;
    default:
      return FileText;
  }
}

function StageDocumentLinking({ subStep }: { subStep: number }) {
  const { documentLinking } = WORKFLOW_STAGE_CONTENT;
  const visibleCount = Math.min(subStep + 1, documentLinking.files.length);
  const isValidating = subStep === 2;
  const isDone = subStep >= 3;

  return (
    <div className="flex h-full flex-col justify-between gap-4 border border-white/10 bg-[#0A0A0A] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-3">
        <span className="font-mono-light text-[10px] uppercase tracking-[0.18em] text-[#6366F1]">
          ATTACHMENTS
        </span>
        <span className="font-mono-light text-[10px] uppercase tracking-[0.14em] text-[#A1A1AA]">
          {isDone
            ? documentLinking.completeLabel
            : isValidating
              ? documentLinking.validatingLabel
              : `${visibleCount} of ${documentLinking.files.length} selected`}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {documentLinking.files.map((file, idx) => {
          const Icon = getFileIcon(file.type);
          const isVisible = idx < visibleCount || isDone;

          return (
            <div
              key={file.name}
              className={cn(
                "flex items-center justify-between gap-3 border p-3.5 transition-all duration-300",
                isVisible
                  ? isDone
                    ? "translate-y-0 border-[#6366F1]/45 bg-[#18181B] opacity-100"
                    : "translate-y-0 border-white/15 bg-[#0F0F11] opacity-100"
                  : "translate-y-1 border-white/[0.06] bg-[#0F0F11] opacity-25"
              )}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center border border-white/10 bg-[#0A0A0A] text-[#6366F1]">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <p className="truncate text-xs font-normal text-white">
                    {file.name}
                  </p>
                  <p className="font-mono-light text-[10px] text-[#71717A]">
                    {file.type} · {file.size}
                  </p>
                </div>
              </div>
              <span
                className={cn(
                  "flex h-4 w-4 shrink-0 items-center justify-center border transition-colors duration-300",
                  isDone
                    ? "border-[#6366F1] bg-[#6366F1]/20 text-[#6366F1]"
                    : "border-white/10 text-transparent"
                )}
              >
                <Check className="h-2.5 w-2.5" aria-hidden="true" />
              </span>
            </div>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
        <div className="flex items-center gap-2">
          <ShieldCheck
            className={cn(
              "h-3.5 w-3.5 transition-colors duration-300",
              isValidating || isDone ? "text-[#6366F1]" : "text-[#71717A]"
            )}
            aria-hidden="true"
          />
          <span className="font-mono-light text-[10px] uppercase tracking-[0.14em] text-[#A1A1AA]">
            {isDone
              ? "Illustrative workspace attachments ready"
              : documentLinking.validatingLabel}
          </span>
        </div>
        <span
          className={cn(
            "font-mono-light text-[10px] uppercase tracking-[0.14em] transition-opacity duration-300",
            isDone ? "opacity-100 text-[#6366F1]" : "opacity-0"
          )}
        >
          LINKED
        </span>
      </div>
    </div>
  );
}

function StageMultiRecipientDispatch({ subStep }: { subStep: number }) {
  const { multiDispatch } = WORKFLOW_STAGE_CONTENT;
  const visibleRecipients = Math.min(subStep + 1, multiDispatch.recipients.length);
  const isValidating = subStep === 2;
  const isReady = subStep >= 3;

  return (
    <div className="flex h-full flex-col justify-between gap-4 border border-white/10 bg-[#0A0A0A] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-3">
        <div className="flex items-center gap-2">
          <span className="font-mono-light text-[10px] uppercase tracking-[0.18em] text-[#6366F1]">
            RECIPIENTS
          </span>
          <span className="font-mono-light text-[10px] text-[#71717A]">
            FROM {multiDispatch.senderAccount}
          </span>
        </div>
        <span className="font-mono-light text-[10px] uppercase tracking-[0.14em] text-[#A1A1AA]">
          {visibleRecipients} / {multiDispatch.recipients.length} QUEUED
        </span>
      </div>

      {/* Recipient chips */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {multiDispatch.recipients.map((email, idx) => {
          const isVisible = idx < visibleRecipients || isReady;

          return (
            <div
              key={email}
              className={cn(
                "flex items-center justify-between gap-2 border px-3 py-3 transition-all duration-300",
                isVisible
                  ? isReady
                    ? "translate-y-0 border-[#6366F1]/50 bg-[#18181B] opacity-100"
                    : "translate-y-0 border-white/15 bg-[#0F0F11] opacity-100"
                  : "translate-y-1 border-white/[0.06] bg-[#0F0F11] opacity-25"
              )}
            >
              <div className="flex items-center gap-2 min-w-0">
                <Mail
                  className="h-3.5 w-3.5 shrink-0 text-[#6366F1]"
                  aria-hidden="true"
                />
                <span className="truncate font-mono-light text-xs text-white">
                  {email}
                </span>
              </div>
              {isReady && (
                <Check
                  className="h-3.5 w-3.5 shrink-0 text-[#6366F1]"
                  aria-hidden="true"
                />
              )}
            </div>
          );
        })}
      </div>

      {/* Illustrative dispatch-ready state (never marked as actually sent) */}
      <div
        className={cn(
          "flex flex-wrap items-center justify-between gap-3 border px-3.5 py-2.5 transition-colors duration-300",
          isReady
            ? "border-[#6366F1]/50 bg-[#18181B]"
            : "border-white/[0.06] bg-[#0F0F11]"
        )}
      >
        <div className="flex items-center gap-2.5">
          <Send
            className={cn(
              "h-3.5 w-3.5 transition-colors duration-300",
              isReady || isValidating ? "text-[#6366F1]" : "text-[#71717A]"
            )}
            aria-hidden="true"
          />
          <span className="font-mono-light text-[11px] uppercase tracking-[0.12em] text-white">
            {isReady
              ? multiDispatch.completeLabel
              : multiDispatch.readinessLabel}
          </span>
        </div>
        <span
          className={cn(
            "inline-flex items-center gap-1.5 border px-2.5 py-1 font-mono-light text-[10px] uppercase tracking-[0.14em] transition-colors duration-300",
            isReady
              ? "border-[#6366F1] bg-[#6366F1]/15 text-white"
              : "border-white/10 text-[#71717A]"
          )}
        >
          {isReady ? "READY TO DISPATCH" : "PREPARING"}
        </span>
      </div>
    </div>
  );
}

export function EmailWorkflowAnimation() {
  const reducedMotion = useReducedMotion();
  const { ref, isInView } = useInView<HTMLDivElement>({
    threshold: 0.12,
    once: false,
  });

  const [activeStageIndex, setActiveStageIndex] = useState(0);
  const [subStep, setSubStep] = useState(reducedMotion ? 3 : 0);
  const [isManualPaused, setIsManualPaused] = useState(false);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  // Sync sub-step when reduced motion preference changes
  useEffect(() => {
    if (reducedMotion) {
      setSubStep(3);
    }
  }, [reducedMotion]);

  // Sub-step progression within the active stage
  useEffect(() => {
    if (reducedMotion || !isInView || subStep >= 3) {
      return;
    }

    const delay = SUBSTEP_DELAYS_MS[subStep] ?? 700;
    const timer = window.setTimeout(() => {
      setSubStep((prev) => Math.min(prev + 1, 3));
    }, delay);

    return () => window.clearTimeout(timer);
  }, [subStep, activeStageIndex, reducedMotion, isInView]);

  // Automatic progression across the 4 workflow stages
  useEffect(() => {
    if (reducedMotion || !isInView || isManualPaused) {
      return;
    }

    const timer = window.setTimeout(() => {
      setActiveStageIndex((prev) => (prev + 1) % WORKFLOW_STAGES.length);
      setSubStep(0);
    }, WORKFLOW_STAGE_CONTENT.stageDurationMs);

    return () => window.clearTimeout(timer);
  }, [activeStageIndex, reducedMotion, isInView, isManualPaused]);

  // Resume automatic mode after idle period when manually paused
  useEffect(() => {
    if (reducedMotion || !isManualPaused) {
      return;
    }

    const idleTimer = window.setTimeout(() => {
      setIsManualPaused(false);
    }, WORKFLOW_STAGE_CONTENT.manualResumeIdleMs);

    return () => window.clearTimeout(idleTimer);
  }, [isManualPaused, activeStageIndex, reducedMotion]);

  const handleSelectStage = useCallback(
    (index: number) => {
      setActiveStageIndex(index);
      setSubStep(reducedMotion ? 3 : 0);
      setIsManualPaused(true);
    },
    [reducedMotion]
  );

  const handleTabKeyDown = useCallback(
    (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
      if (event.key === "ArrowRight") {
        event.preventDefault();
        const nextIndex = (index + 1) % WORKFLOW_STAGES.length;
        handleSelectStage(nextIndex);
        tabRefs.current[nextIndex]?.focus();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        const prevIndex =
          (index - 1 + WORKFLOW_STAGES.length) % WORKFLOW_STAGES.length;
        handleSelectStage(prevIndex);
        tabRefs.current[prevIndex]?.focus();
      }
    },
    [handleSelectStage]
  );

  const activeStage = WORKFLOW_STAGES[activeStageIndex];

  return (
    <div ref={ref} className="border border-white/10 bg-[#0F0F11]">
      {/* Top Status Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] px-5 py-3">
        <span className="font-mono-light text-[11px] uppercase tracking-[0.18em] text-[#71717A]">
          WORKFLOW PIPELINE // ILLUSTRATIVE PREVIEW
        </span>

        <div className="flex flex-wrap items-center gap-3">
          {!reducedMotion && isManualPaused && (
            <button
              type="button"
              onClick={() => setIsManualPaused(false)}
              className="inline-flex items-center gap-1.5 border border-white/10 bg-[#0A0A0A] px-2.5 py-1 font-mono-light text-[10px] uppercase tracking-[0.12em] text-[#A1A1AA] transition-colors hover:border-[#6366F1]/60 hover:text-white"
              aria-label="Resume automatic workflow progression"
            >
              <Play className="h-2.5 w-2.5 text-[#6366F1]" aria-hidden="true" />
              Resume Auto
            </button>
          )}
          {!reducedMotion && !isManualPaused && (
            <span className="hidden items-center gap-1.5 font-mono-light text-[10px] uppercase tracking-[0.12em] text-[#71717A] sm:inline-flex">
              <Pause className="h-2.5 w-2.5 opacity-60" aria-hidden="true" />
              Auto Cycle
            </span>
          )}
          <div className="flex items-center gap-2">
            <span className="h-1.5 w-1.5 bg-[#6366F1]" aria-hidden="true" />
            <span
              className="font-mono-light text-[11px] uppercase tracking-[0.14em] text-white"
              aria-live="polite"
            >
              {activeStage.code}
            </span>
          </div>
        </div>
      </div>

      {/* Main Feature-Driven Stage Viewport */}
      <div
        id={`workflow-panel-${activeStage.id}`}
        role="tabpanel"
        aria-labelledby={`workflow-tab-${activeStage.id}`}
        className="min-h-[280px] p-4 sm:p-6 lg:h-[264px] lg:min-h-[264px]"
      >
        {activeStage.id === "prompt-draft" && (
          <StagePromptDraft subStep={subStep} reducedMotion={reducedMotion} />
        )}
        {activeStage.id === "ai-refinement" && (
          <StageAiRefinement subStep={subStep} />
        )}
        {activeStage.id === "document-linking" && (
          <StageDocumentLinking subStep={subStep} />
        )}
        {activeStage.id === "multi-dispatch" && (
          <StageMultiRecipientDispatch subStep={subStep} />
        )}
      </div>

      {/* Connected Interactive Stage Tabs */}
      <div
        role="tablist"
        aria-label="Intelligent email workflow stages"
        className="grid grid-cols-1 border-t border-white/[0.06] sm:grid-cols-2 lg:grid-cols-4"
      >
        {WORKFLOW_STAGES.map((stage, idx) => {
          const isActive = idx === activeStageIndex;

          return (
            <button
              key={stage.id}
              ref={(el) => {
                tabRefs.current[idx] = el;
              }}
              id={`workflow-tab-${stage.id}`}
              type="button"
              role="tab"
              aria-selected={isActive}
              tabIndex={isActive ? 0 : -1}
              aria-controls={`workflow-panel-${stage.id}`}
              onClick={() => handleSelectStage(idx)}
              onKeyDown={(e) => handleTabKeyDown(e, idx)}
              className={cn(
                "group relative flex min-h-[56px] flex-col items-start justify-center border-b border-white/[0.06] px-4 py-3 text-left transition-colors duration-200 sm:border-r lg:border-b-0 lg:last:border-r-0",
                isActive
                  ? "bg-white/[0.03] text-white"
                  : "bg-transparent text-[#71717A] hover:bg-white/[0.015] hover:text-[#A1A1AA]"
              )}
            >
              {/* Active top accent bar */}
              <span
                aria-hidden="true"
                className={cn(
                  "absolute left-0 top-0 h-[2px] w-full transition-colors duration-300",
                  isActive ? "bg-[#6366F1]" : "bg-transparent"
                )}
              />

              <div className="flex w-full items-center justify-between gap-2">
                <span
                  className={cn(
                    "font-mono-light text-[10px] uppercase tracking-[0.14em]",
                    isActive ? "text-[#6366F1]" : "text-[#71717A]"
                  )}
                >
                  {stage.code}
                </span>
                {idx < WORKFLOW_STAGES.length - 1 && (
                  <ArrowRight
                    className={cn(
                      "hidden h-3 w-3 lg:block transition-colors",
                      isActive ? "text-[#6366F1]" : "text-white/15"
                    )}
                    aria-hidden="true"
                  />
                )}
              </div>

              <span className="mt-1 text-xs font-normal tracking-tight text-inherit">
                {stage.shortTitle}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
