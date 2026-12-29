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
      className="flex h-48 w-full flex-col justify-between overflow-hidden border-b border-white/[0.06] bg-[#0A0A0A] p-3.5 select-none"
    >
      {/* Stage 1: Prompt bar */}
      <div className="border border-white/10 bg-[#0F0F11] px-2.5 py-2">
        <div className="flex items-center justify-between gap-2">
          <span className="font-mono-light text-[9px] uppercase tracking-[0.18em] text-[#71717A]">
            PROMPT
          </span>
          <Sparkles className="h-3 w-3 text-[#6366F1]" aria-hidden="true" />
        </div>
        <p className="mt-1 truncate text-[11px] font-light text-white/90">
          {AI_ASSISTANT_DEMO.promptText}
        </p>
      </div>

      {/* Stage 2 & 4: AI processing / completion status */}
      <div className="flex items-center justify-between gap-2 px-0.5 py-1">
        <div className="flex items-center gap-2 min-w-0">
          {isCompleted ? (
            <span className="flex h-3.5 w-3.5 shrink-0 items-center justify-center border border-[#6366F1]/60 bg-[#6366F1]/15 text-[#6366F1]">
              <Check className="h-2.5 w-2.5" aria-hidden="true" />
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
              "truncate font-mono-light text-[10px] tracking-[0.06em] transition-colors duration-300",
              isProcessing || isCompleted ? "text-white" : "text-[#A1A1AA]"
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
        <span className="font-mono-light text-[9px] uppercase tracking-[0.14em] text-[#71717A] shrink-0">
          {isCompleted ? "READY" : "AI"}
        </span>
      </div>

      {/* Stage 3: Gradual email content */}
      <div
        className={cn(
          "flex h-[76px] flex-col justify-center gap-1 border px-2.5 py-2 transition-colors duration-300",
          isCompleted
            ? "border-[#6366F1]/40 bg-[#18181B]/70"
            : "border-white/[0.08] bg-[#0F0F11]"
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
                "flex items-center gap-1 text-[11px] font-light leading-tight transition-all duration-300",
                isShown
                  ? "translate-y-0 opacity-100 text-white/90"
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
