import { Check, Paperclip } from "lucide-react";

import { SMART_COMPOSITION_DEMO } from "@/constants/landingAnimations";
import { useAnimationCycle } from "@/hooks/useAnimationCycle";
import { cn } from "@/utils/cn";

export function SmartEmailCompositionAnimation() {
  const { ref, step } = useAnimationCycle({
    stepDurations: SMART_COMPOSITION_DEMO.stepDurations,
    reducedMotionStep: 4,
  });

  const showTo = step >= 0;
  const showSubject = step >= 1;
  const showBody = step >= 2;
  const showAttachment = step >= 3;
  const isReady = step >= 4;

  return (
    <div
      ref={ref}
      role="img"
      aria-label="Illustrative Smart Email Composition interface showing connected sender account, recipient, subject, message draft, and attachment chip"
      className="flex h-48 w-full flex-col justify-between overflow-hidden border-b border-white/[0.06] bg-[#0A0A0A] p-3.5 select-none"
    >
      {/* Connected account header */}
      <div className="flex items-center justify-between gap-2 border-b border-white/[0.06] pb-2">
        <div className="flex items-center gap-1.5 min-w-0">
          <span
            aria-hidden="true"
            className="h-1.5 w-1.5 shrink-0 bg-[#6366F1]"
          />
          <span className="truncate font-mono-light text-[9px] uppercase tracking-[0.14em] text-[#A1A1AA]">
            {SMART_COMPOSITION_DEMO.accountLabel}
          </span>
        </div>
        <span
          className={cn(
            "inline-flex items-center gap-1 font-mono-light text-[9px] uppercase tracking-[0.12em] transition-opacity duration-300 shrink-0",
            isReady ? "opacity-100 text-[#6366F1]" : "opacity-55 text-[#71717A]"
          )}
        >
          {isReady && <Check className="h-2.5 w-2.5" aria-hidden="true" />}
          {isReady ? SMART_COMPOSITION_DEMO.readyLabel : "COMPOSE"}
        </span>
      </div>

      {/* Recipient & Subject fields */}
      <div className="space-y-1.5">
        <div
          className={cn(
            "flex items-center gap-2 border px-2 py-1 text-[11px] transition-colors duration-300",
            step === 0
              ? "border-[#6366F1]/70 bg-[#18181B]"
              : "border-white/[0.08] bg-[#0F0F11]"
          )}
        >
          <span className="font-mono-light text-[9px] uppercase tracking-[0.12em] text-[#71717A] shrink-0">
            To
          </span>
          <span
            className={cn(
              "truncate font-light transition-opacity duration-300",
              showTo ? "opacity-100 text-white" : "opacity-0"
            )}
          >
            {SMART_COMPOSITION_DEMO.toLabel}
          </span>
        </div>

        <div
          className={cn(
            "flex items-center gap-2 border px-2 py-1 text-[11px] transition-colors duration-300",
            step === 1
              ? "border-[#6366F1]/70 bg-[#18181B]"
              : "border-white/[0.08] bg-[#0F0F11]"
          )}
        >
          <span className="font-mono-light text-[9px] uppercase tracking-[0.12em] text-[#71717A] shrink-0">
            Subject
          </span>
          <span
            className={cn(
              "truncate font-light transition-all duration-300",
              showSubject
                ? "translate-x-0 opacity-100 text-white"
                : "-translate-x-1 opacity-0"
            )}
          >
            {SMART_COMPOSITION_DEMO.subjectLabel}
          </span>
        </div>
      </div>

      {/* Body preview + Attachment chip */}
      <div
        className={cn(
          "flex flex-col justify-between gap-1.5 border px-2.5 py-2 transition-colors duration-300",
          step === 2
            ? "border-[#6366F1]/50 bg-[#18181B]/70"
            : "border-white/[0.08] bg-[#0F0F11]"
        )}
      >
        <div className="space-y-0.5">
          {SMART_COMPOSITION_DEMO.bodyLines.map((line) => (
            <p
              key={line}
              className={cn(
                "truncate text-[10.5px] font-light leading-snug transition-opacity duration-500",
                showBody ? "opacity-100 text-[#A1A1AA]" : "opacity-0"
              )}
            >
              {line}
            </p>
          ))}
        </div>

        <div className="flex items-center justify-between gap-2 pt-0.5">
          <div
            className={cn(
              "inline-flex max-w-full items-center gap-1.5 border px-2 py-0.5 text-[10px] transition-all duration-300",
              showAttachment
                ? "translate-y-0 border-[#6366F1]/45 bg-[#18181B] opacity-100 text-white"
                : "translate-y-1 border-transparent opacity-0"
            )}
          >
            <Paperclip
              className="h-2.5 w-2.5 shrink-0 text-[#6366F1]"
              aria-hidden="true"
            />
            <span className="truncate font-mono-light text-[9.5px]">
              {SMART_COMPOSITION_DEMO.attachmentName}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
