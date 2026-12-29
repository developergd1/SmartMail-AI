import { Check, Cloud, FileText } from "lucide-react";

import { DOCUMENT_MANAGEMENT_DEMO } from "@/constants/landingAnimations";
import { useAnimationCycle } from "@/hooks/useAnimationCycle";
import { cn } from "@/utils/cn";

const PROGRESS_BY_STEP = [12, 64, 100, 100, 100] as const;

export function DocumentManagementAnimation() {
  const { ref, step } = useAnimationCycle({
    stepDurations: DOCUMENT_MANAGEMENT_DEMO.stepDurations,
    reducedMotionStep: 4,
  });

  const progress = PROGRESS_BY_STEP[step] ?? 100;
  const isValidating = step === 3;
  const isStored = step >= 4;

  return (
    <div
      ref={ref}
      role="img"
      aria-label="Illustrative Document Management interface showing file selection, upload progress, validation, and secure workspace storage"
      className="flex h-56 w-full flex-col justify-between overflow-hidden border-b border-white/10 bg-[#0A0A0A] p-4 select-none"
    >
      {/* Stage 1: Selected document card */}
      <div className="flex items-center justify-between gap-2.5 border border-white/15 bg-[#0F0F11] px-3 py-2.5">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center border border-white/10 bg-[#18181B] text-[#6366F1]">
            <FileText className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium text-white">
              {DOCUMENT_MANAGEMENT_DEMO.fileName}
            </p>
            <p className="font-mono-light text-xs text-[#A1A1AA]">
              {DOCUMENT_MANAGEMENT_DEMO.fileSize}
            </p>
          </div>
        </div>
        <span className="font-mono-light text-xs font-medium text-[#D4D4D8] shrink-0">
          {progress}%
        </span>
      </div>

      {/* Stage 2: Progress bar */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between font-mono-light text-xs uppercase tracking-[0.1em] text-[#A1A1AA]">
          <span>{step < 2 ? "Uploading" : "Transfer complete"}</span>
          <span>{progress}%</span>
        </div>
        <div className="h-1.5 w-full overflow-hidden bg-white/10">
          <div
            className="h-full bg-[#6366F1] transition-[width] duration-700 ease-out"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      {/* Stages 3, 4, 5: Validation + Cloud Storage + Checkmark */}
      <div className="space-y-2 border border-white/10 bg-[#0F0F11] px-3 py-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <span
              aria-hidden="true"
              className={cn(
                "h-2 w-2 shrink-0 transition-colors duration-300",
                isValidating || isStored ? "bg-[#6366F1]" : "bg-white/20"
              )}
            />
            <span
              className={cn(
                "truncate text-xs font-normal transition-colors duration-300",
                isValidating
                  ? "text-white"
                  : isStored
                    ? "text-[#D4D4D8]"
                    : "text-[#A1A1AA]"
              )}
            >
              {DOCUMENT_MANAGEMENT_DEMO.validatingLabel}
            </span>
          </div>
          {isStored && (
            <Check
              className="h-3.5 w-3.5 shrink-0 text-[#6366F1]"
              aria-hidden="true"
            />
          )}
        </div>

        <div className="flex items-center justify-between gap-2 border-t border-white/10 pt-2">
          <div className="flex items-center gap-2 min-w-0">
            <Cloud
              className={cn(
                "h-3.5 w-3.5 shrink-0 transition-colors duration-300",
                isStored ? "text-[#6366F1]" : "text-[#A1A1AA]"
              )}
              aria-hidden="true"
            />
            <span
              className={cn(
                "truncate text-xs font-normal transition-colors duration-300",
                isStored ? "text-white" : "text-[#A1A1AA]"
              )}
            >
              {DOCUMENT_MANAGEMENT_DEMO.storedLabel}
            </span>
          </div>
          <span
            className={cn(
              "inline-flex items-center gap-1 font-mono-light text-xs uppercase tracking-[0.1em] transition-opacity duration-300 shrink-0",
              isStored ? "opacity-100 text-[#6366F1]" : "opacity-0"
            )}
          >
            <Check className="h-3 w-3" aria-hidden="true" />
            OK
          </span>
        </div>
      </div>
    </div>
  );
}
