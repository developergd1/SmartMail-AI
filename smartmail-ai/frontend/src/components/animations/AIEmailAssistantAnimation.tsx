import { Check, Sparkles } from "lucide-react";

import { AI_ASSISTANT_DEMO } from "@/constants/landingAnimations";
import { useAnimationCycle } from "@/hooks/useAnimationCycle";
import { cn } from "@/utils/cn";

export function AIEmailAssistantAnimation() {
  const { ref, step, reducedMotion } = useAnimationCycle({
    stepDurations: AI_ASSISTANT_DEMO.stepDurations,
    reducedMotionStep: 5,
  });

  const isProcessing = step === 1;
  const isCompleted = step >= 5;
  const visibleLines = step >= 4 ? 3 : step === 3 ? 2 : step === 2 ? 1 : 0;

  return (
    <div
      ref={ref}
      role="img"
      aria-label="Illustrative AI Email Assistant workflow: prompt input, AI generation, and completed draft preview"
      className="flex h-56 w-full flex-col justify-between overflow-hidden border-b border-white/10 bg-[#0A0A0A] p-4 select-none"
    >
      {/* Stage 1: Prompt bar */}
      <div className="border border-white/15 bg-[#0F0F11] px-3 py-2.5">
        <div className="flex items-center justify-between gap-2">
          <span className="font-mono-light text-xs uppercase tracking-[0.12em] text-[#A1A1AA]">
            Prompt
          </span>
          <Sparkles className="h-3.5 w-3.5 text-[#6366F1]" aria-hidden="true" />
        </div>
        <p className="mt-1 truncate text-sm font-normal text-white">
          {AI_ASSISTANT_DEMO.promptText}
        </p>
      </div>

      {/* Stage 2 & 4: AI processing / completion status */}
      <div className="flex items-center justify-between gap-2 px-0.5 py-1">
        <div className="flex items-center gap-2 min-w-0">
          {isCompleted ? (
            <span className="flex h-4 w-4 shrink-0 items-center justify-center border border-[#6366F1]/60 bg-[#6366F1]/15 text-[#6366F1]">
              <Check className="h-3 w-3" aria-hidden="true" />
            </span>
          ) : (
            <span
              aria-hidden="true"
              className={cn(
                "h-2 w-2 shrink-0 transition-colors duration-300",
                isProcessing
                  ? "bg-[#6366F1]"
                  : visibleLines > 0
                    ? "bg-[#6366F1]/75"
                    : "bg-white/20"
              )}
            />
          )}
          <span
            className={cn(
              "truncate text-xs font-medium transition-colors duration-300",
              isProcessing || isCompleted ? "text-white" : "text-[#D4D4D8]"
            )}
          >
            {isCompleted
              ? AI_ASSISTANT_DEMO.completedLabel
              : isProcessing
                ? AI_ASSISTANT_DEMO.processingLabel
                : visibleLines > 0
                  ? "Drafting email..."
                  : "Prompt queued"}
          </span>
        </div>
        <span className="font-mono-light text-xs uppercase tracking-[0.12em] text-[#A1A1AA] shrink-0">
          {isCompleted ? "READY" : "AI"}
        </span>
      </div>

      {/* Stage 3: Gradual email content */}
      <div
        className={cn(
          "flex h-[84px] flex-col justify-center gap-1.5 border px-3 py-2 transition-colors duration-300",
          isCompleted
            ? "border-[#6366F1]/40 bg-[#18181B]/70"
            : "border-white/10 bg-[#0F0F11]"
        )}
      >
        {AI_ASSISTANT_DEMO.generatedLines.map((line, index) => {
          const isShown = index < visibleLines;
          const isTypingLine =
            !isCompleted && !reducedMotion && index === visibleLines - 1;
          return (
            <div
              key={line}
              className={cn(
                "flex items-center gap-1 text-xs font-normal leading-snug transition-all duration-300",
                isShown
                  ? "translate-y-0 opacity-100 text-white"
                  : "translate-y-1 opacity-0 text-white/0"
              )}
            >
              <span className="truncate">{line}</span>
              {isTypingLine && (
                <span
                  aria-hidden="true"
                  className="anim-caret inline-block h-3 w-[2px] shrink-0 bg-[#6366F1]"
                />
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
