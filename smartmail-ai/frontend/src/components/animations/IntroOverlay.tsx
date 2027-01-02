import { useEffect, useState } from "react";

import { GrowthIndiaLogo } from "@/components/common/BrandMark";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { cn } from "@/utils/cn";

export function IntroOverlay() {
  const reducedMotion = useReducedMotion();
  const [phase, setPhase] = useState<"entering" | "fading" | "done">(() =>
    reducedMotion ? "done" : "entering"
  );

  useEffect(() => {
    if (reducedMotion) {
      setPhase("done");
      return;
    }

    const fadeTimer = window.setTimeout(() => {
      setPhase("fading");
    }, 1350);

    const doneTimer = window.setTimeout(() => {
      setPhase("done");
    }, 2000);

    return () => {
      window.clearTimeout(fadeTimer);
      window.clearTimeout(doneTimer);
    };
  }, [reducedMotion]);

  if (phase === "done") {
    return null;
  }

  return (
    <div
      aria-hidden="true"
      className={cn(
        "pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-[#0A0A0A] transition-opacity duration-600 ease-out",
        phase === "fading" ? "opacity-0" : "opacity-100"
      )}
    >
      <div
        className={cn(
          "flex flex-col items-center gap-4 px-6 text-center transition-all duration-700 ease-out",
          phase === "fading"
            ? "-translate-y-4 opacity-0"
            : "translate-y-0 opacity-100"
        )}
      >
        <GrowthIndiaLogo size="hero" />
        <div className="growth-brand-rule h-[2px] w-36" />
        <div className="flex flex-col items-center gap-1">
          <div className="flex items-baseline gap-2">
            <span className="text-xl font-light tracking-[0.16em] uppercase text-white sm:text-2xl">
              SmartMail
            </span>
            <span className="font-mono-light text-sm tracking-[0.2em] uppercase text-[#0898A8]">
              AI
            </span>
          </div>
          <span className="font-mono-light text-[11px] uppercase tracking-[0.28em] text-[#E8A818]">
            AI-POWERED EMAIL WORKSPACE
          </span>
        </div>
      </div>
    </div>
  );
}
