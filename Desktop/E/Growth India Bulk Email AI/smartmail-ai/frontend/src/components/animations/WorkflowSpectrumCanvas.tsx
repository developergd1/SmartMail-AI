import { useCallback, useEffect, useState } from "react";

import {
  type CanvasDrawContext,
  useCanvas2DAnimation,
} from "@/components/animations/canvasUtils";
import { useReducedMotion } from "@/hooks/useReducedMotion";

const BAR_COUNT = 72;

const WORKFLOW_STAGES = [
  "STAGE 01 // PROMPT & DRAFT",
  "STAGE 02 // AI REFINEMENT",
  "STAGE 03 // DOCUMENT LINKING",
  "STAGE 04 // MULTI-RECIPIENT DISPATCH",
];

function isIndigoBar(index: number): boolean {
  return (index >= 14 && index <= 24) || (index >= 46 && index <= 57);
}

export function WorkflowSpectrumCanvas() {
  const reducedMotion = useReducedMotion();
  const [activeStageIndex, setActiveStageIndex] = useState(0);

  useEffect(() => {
    if (reducedMotion) {
      return;
    }
    const interval = window.setInterval(() => {
      setActiveStageIndex((prev) => (prev + 1) % WORKFLOW_STAGES.length);
    }, 2400);
    return () => window.clearInterval(interval);
  }, [reducedMotion]);

  const draw = useCallback(
    ({ ctx, width, height, timeSeconds }: CanvasDrawContext) => {
      const padX = 0;
      const usableW = width - padX * 2;
      const step = usableW / BAR_COUNT;
      const barW = Math.max(2, step * 0.56);
      const maxBarH = height * 0.84;

      for (let i = 0; i < BAR_COUNT; i += 1) {
        const normalized = i / BAR_COUNT;
        const primaryWave = Math.sin(normalized * 9.0 - timeSeconds * 2.1);
        const harmonic = Math.cos(normalized * 17.0 + timeSeconds * 1.4);
        const envelope = 0.35 + 0.65 * Math.sin(normalized * Math.PI);
        const magnitude =
          0.16 +
          ((primaryWave * 0.5 + harmonic * 0.5 + 1) * 0.5) * 0.72 * envelope;

        const barH = Math.max(6, maxBarH * magnitude);
        const x = padX + i * step + (step - barW) * 0.5;
        const y = height - barH;

        ctx.fillStyle = isIndigoBar(i)
          ? "rgba(99, 102, 241, 0.92)"
          : "rgba(255, 255, 255, 0.24)";
        ctx.fillRect(x, y, barW, barH);
      }
    },
    []
  );

  const { containerRef, canvasRef } = useCanvas2DAnimation(draw);

  return (
    <div className="border border-white/10 bg-[#0F0F11]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] px-5 py-3">
        <span className="font-mono-light text-[11px] uppercase tracking-[0.18em] text-[#71717A]">
          WORKFLOW VISUALIZER // 72-CHANNEL PIPELINE
        </span>
        <div className="flex items-center gap-2.5">
          <span
            className="h-1.5 w-1.5 bg-[#6366F1]"
            aria-hidden="true"
          />
          <span className="font-mono-light text-[11px] uppercase tracking-[0.14em] text-white">
            {WORKFLOW_STAGES[activeStageIndex]}
          </span>
        </div>
      </div>

      <div ref={containerRef} className="h-44 w-full px-4 py-6 sm:h-52 sm:px-6">
        <canvas
          ref={canvasRef}
          aria-label="72-bar intelligent email workflow spectrum visualization"
          role="img"
          className="block h-full w-full"
        />
      </div>

      <div className="grid grid-cols-2 border-t border-white/[0.06] text-[11px] font-mono-light uppercase tracking-[0.14em] text-[#71717A] lg:grid-cols-4">
        {WORKFLOW_STAGES.map((stage, idx) => (
          <div
            key={stage}
            className={`border-b border-white/[0.06] px-4 py-3 lg:border-b-0 lg:border-r lg:last:border-r-0 ${
              idx === activeStageIndex ? "text-white bg-white/[0.02]" : ""
            }`}
          >
            {stage}
          </div>
        ))}
      </div>
    </div>
  );
}
