import { Check } from "lucide-react";

import { EMAIL_TRACKING_DEMO } from "@/constants/landingAnimations";
import { useAnimationCycle } from "@/hooks/useAnimationCycle";
import { cn } from "@/utils/cn";

export function EmailActivityTrackingAnimation() {
  const { ref, step } = useAnimationCycle({
    stepDurations: EMAIL_TRACKING_DEMO.stepDurations,
    reducedMotionStep: 3,
  });

  return (
    <div
      ref={ref}
      role="img"
      aria-label="Conceptual Email Activity Tracking timeline showing email drafted, email sent, and delivered states"
      className="flex h-48 w-full flex-col justify-between overflow-hidden border-b border-white/[0.06] bg-[#0A0A0A] p-3.5 select-none"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
        <span className="font-mono-light text-[9px] uppercase tracking-[0.16em] text-[#71717A]">
          ACTIVITY LOG
        </span>
        <span className="font-mono-light text-[9px] uppercase tracking-[0.14em] text-[#A1A1AA]">
          {step >= 3 ? "SYNCED" : `0${Math.min(step + 1, 3)} / 03`}
        </span>
      </div>

      {/* Vertical timeline */}
      <div className="relative flex flex-1 flex-col justify-center gap-3 pt-1">
        {EMAIL_TRACKING_DEMO.stages.map((item, idx) => {
          const isCompleted = step > idx || step >= 3;
          const isActive = step === idx && step < 3;
          const isVisible = step >= idx;

          return (
            <div key={item.id} className="relative flex items-start gap-2.5">
              {/* Thin vertical connecting line */}
              {idx < EMAIL_TRACKING_DEMO.stages.length - 1 && (
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute left-[7px] top-4 h-[22px] w-px transition-colors duration-300",
                    isCompleted ? "bg-[#6366F1]/60" : "bg-white/10"
                  )}
                />
              )}

              {/* Status indicator */}
              <div
                className={cn(
                  "mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center border transition-colors duration-300",
                  isCompleted
                    ? "border-[#6366F1] bg-[#6366F1]/20 text-[#6366F1]"
                    : isActive
                      ? "border-[#6366F1] bg-[#6366F1] text-white"
                      : "border-white/15 bg-[#0F0F11] text-[#71717A]"
                )}
              >
                {isCompleted ? (
                  <Check className="h-2.5 w-2.5" aria-hidden="true" />
                ) : (
                  <span
                    aria-hidden="true"
                    className={cn(
                      "h-1.5 w-1.5",
                      isActive ? "bg-white" : "bg-white/25"
                    )}
                  />
                )}
              </div>

              {/* Label + timestamp */}
              <div
                className={cn(
                  "flex flex-1 items-baseline justify-between gap-2 min-w-0 transition-opacity duration-300",
                  isVisible ? "opacity-100" : "opacity-45"
                )}
              >
                <div className="min-w-0">
                  <p
                    className={cn(
                      "truncate text-[11px] font-normal leading-tight transition-colors duration-300",
                      isActive || isCompleted ? "text-white" : "text-[#71717A]"
                    )}
                  >
                    {item.label}
                  </p>
                  <p className="truncate text-[9.5px] font-light text-[#71717A]">
                    {item.detail}
                  </p>
                </div>
                <span className="font-mono-light text-[9px] text-[#71717A] shrink-0">
                  {isVisible ? item.timeLabel : "--:--"}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
