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
      className="flex h-48 w-full flex-col justify-between overflow-hidden border-b border-white/[0.06] bg-[#0A0A0A] p-3.5 select-none"
    >
      {/* Stage 1: Selected document card */}
      <div className="flex items-center justify-between gap-2.5 border border-white/10 bg-[#0F0F11] px-2.5 py-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center border border-white/10 bg-[#18181B] text-[#6366F1]">
            <FileText className="h-3.5 w-3.5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-[11px] font-normal text-white">
              {DOCUMENT_MANAGEMENT_DEMO.fileName}
            </p>
            <p className="font-mono-light text-[9.5px] text-[#71717A]">
              {DOCUMENT_MANAGEMENT_DEMO.fileSize}
            </p>
          </div>
        </div>
        <span className="font-mono-light text-[10px] text-[#A1A1AA] shrink-0">
          {progress}%
        </span>
      </div>

      {/* Stage 2: Progress bar */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between font-mono-light text-[9px] uppercase tracking-[0.14em] text-[#71717A]">
          <span>{step < 2 ? "Uploading" : "Transfer complete"}</span>
          <span>{progress}%</span>
        </div>
        <div className="h-1 w-full overflow-hidden bg-white/10">
          <div
            className="h-full bg-[#6366F1] transition-[width] duration-700 ease-out"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      {/* Stages 3, 4, 5: Validation + Cloud Storage + Checkmark */}
      <div className="space-y-1.5 border border-white/[0.08] bg-[#0F0F11] px-2.5 py-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <span
              aria-hidden="true"
              className={cn(
                "h-1.5 w-1.5 shrink-0 transition-colors duration-300",
                isValidating || isStored ? "bg-[#6366F1]" : "bg-white/20"
              )}
            />
            <span
              className={cn(
                "truncate font-mono-light text-[10px] transition-colors duration-300",
                isValidating
                  ? "text-white"
                  : isStored
                    ? "text-[#A1A1AA]"
                    : "text-[#71717A]"
              )}
            >
              {DOCUMENT_MANAGEMENT_DEMO.validatingLabel}
            </span>
          </div>
          {isStored && (
            <Check
              className="h-3 w-3 shrink-0 text-[#6366F1]"
              aria-hidden="true"
            />
          )}
        </div>

        <div className="flex items-center justify-between gap-2 border-t border-white/[0.06] pt-1.5">
          <div className="flex items-center gap-2 min-w-0">
            <Cloud
              className={cn(
                "h-3 w-3 shrink-0 transition-colors duration-300",
                isStored ? "text-[#6366F1]" : "text-[#71717A]"
              )}
              aria-hidden="true"
            />
            <span
              className={cn(
                "truncate font-mono-light text-[10px] transition-colors duration-300",
                isStored ? "text-white" : "text-[#71717A]"
              )}
            >
              {DOCUMENT_MANAGEMENT_DEMO.storedLabel}
            </span>
          </div>
          <span
            className={cn(
              "inline-flex items-center gap-1 font-mono-light text-[9px] uppercase tracking-[0.12em] transition-opacity duration-300 shrink-0",
              isStored ? "opacity-100 text-[#6366F1]" : "opacity-0"
            )}
          >
            <Check className="h-2.5 w-2.5" aria-hidden="true" />
            OK
          </span>
        </div>
      </div>
    </div>
  );
}
