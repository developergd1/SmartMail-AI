import { useCallback } from "react";

import {
  type CanvasDrawContext,
  useCanvas2DAnimation,
} from "@/components/animations/canvasUtils";
import type { FeatureItem } from "@/constants/landing";

function FeatureCanvasShell({
  draw,
  label,
}: {
  draw: (context: CanvasDrawContext) => void;
  label: string;
}) {
  const { containerRef, canvasRef } = useCanvas2DAnimation(draw);

  return (
    <div
      ref={containerRef}
      aria-label={label}
      role="img"
      className="h-28 w-full border-b border-white/[0.06] bg-[#0A0A0A]"
    >
      <canvas ref={canvasRef} className="block h-full w-full" />
    </div>
  );
}

function WaveformCanvas() {
  const draw = useCallback(({ ctx, width, height, timeSeconds }: CanvasDrawContext) => {
    const midY = height * 0.5;
    const waves = [
      { amp: height * 0.24, freq: 0.032, speed: 2.2, color: "rgba(99, 102, 241, 0.9)" },
      { amp: height * 0.16, freq: 0.048, speed: -1.6, color: "rgba(255, 255, 255, 0.35)" },
    ];

    for (const wave of waves) {
      ctx.beginPath();
      for (let x = 0; x <= width; x += 3) {
        const envelope = Math.sin((x / width) * Math.PI);
        const y =
          midY +
          Math.sin(x * wave.freq - timeSeconds * wave.speed) *
            wave.amp *
            envelope;
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = wave.color;
      ctx.lineWidth = 1.25;
      ctx.stroke();
    }
  }, []);

  return (
    <FeatureCanvasShell
      draw={draw}
      label="Travelling waveform animation for AI Email Assistant"
    />
  );
}

function BlockGridCanvas() {
  const draw = useCallback(({ ctx, width, height, timeSeconds }: CanvasDrawContext) => {
    const cols = 8;
    const rows = 4;
    const padX = 18;
    const padY = 16;
    const gap = 4;
    const cellW = (width - padX * 2 - gap * (cols - 1)) / cols;
    const cellH = (height - padY * 2 - gap * (rows - 1)) / rows;

    for (let r = 0; r < rows; r += 1) {
      for (let c = 0; c < cols; c += 1) {
        const phase = (c * 0.55 + r * 0.8 + timeSeconds * 1.6) % (Math.PI * 2);
        const pulse = (Math.sin(phase) + 1) * 0.5;
        const isAccent = (r + c) % 5 === 0 && pulse > 0.62;

        ctx.fillStyle = isAccent
          ? `rgba(99, 102, 241, ${0.3 + pulse * 0.65})`
          : `rgba(255, 255, 255, ${0.04 + pulse * 0.14})`;

        const x = padX + c * (cellW + gap);
        const y = padY + r * (cellH + gap);
        ctx.fillRect(x, y, cellW, cellH);
      }
    }
  }, []);

  return (
    <FeatureCanvasShell
      draw={draw}
      label="Animated block grid for Smart Email Composition"
    />
  );
}

function FourLinesCanvas() {
  const draw = useCallback(({ ctx, width, height, timeSeconds }: CanvasDrawContext) => {
    const lineCount = 4;
    const padX = 20;
    const usableW = width - padX * 2;
    const spacing = height / (lineCount + 1);

    for (let i = 0; i < lineCount; i += 1) {
      const y = spacing * (i + 1);
      ctx.strokeStyle = "rgba(255, 255, 255, 0.14)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(padX, y);
      ctx.lineTo(padX + usableW, y);
      ctx.stroke();

      const progress = ((timeSeconds * (0.28 + i * 0.08) + i * 0.25) % 1);
      const segW = usableW * 0.26;
      const segX = padX + (usableW - segW) * progress;

      ctx.strokeStyle = i % 2 === 0 ? "#6366F1" : "rgba(255, 255, 255, 0.72)";
      ctx.lineWidth = 1.75;
      ctx.beginPath();
      ctx.moveTo(segX, y);
      ctx.lineTo(segX + segW, y);
      ctx.stroke();
    }
  }, []);

  return (
    <FeatureCanvasShell
      draw={draw}
      label="Four animated horizontal lines for Document Management"
    />
  );
}

function ContextRingCanvas() {
  const draw = useCallback(({ ctx, width, height, timeSeconds }: CanvasDrawContext) => {
    const cx = width * 0.5;
    const cy = height * 0.5;
    const outerR = Math.min(width, height) * 0.34;
    const innerR = outerR * 0.64;

    ctx.strokeStyle = "rgba(255, 255, 255, 0.10)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(cx, cy, outerR, 0, Math.PI * 2);
    ctx.stroke();

    const startA = timeSeconds * 0.9;
    ctx.strokeStyle = "#6366F1";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(cx, cy, outerR, startA, startA + Math.PI * 0.85);
    ctx.stroke();

    const startB = -timeSeconds * 0.65;
    ctx.strokeStyle = "rgba(255, 255, 255, 0.55)";
    ctx.lineWidth = 1.25;
    ctx.beginPath();
    ctx.arc(cx, cy, innerR, startB, startB + Math.PI * 1.15);
    ctx.stroke();

    ctx.fillStyle = "#6366F1";
    ctx.fillRect(cx - 2, cy - 2, 4, 4);
  }, []);

  return (
    <FeatureCanvasShell
      draw={draw}
      label="Animated context ring for Email Activity Tracking"
    />
  );
}

export function FeatureAnimation({
  type,
}: {
  type: FeatureItem["animationKey"];
}) {
  switch (type) {
    case "waveform":
      return <WaveformCanvas />;
    case "grid":
      return <BlockGridCanvas />;
    case "lines":
      return <FourLinesCanvas />;
    case "ring":
      return <ContextRingCanvas />;
  }
}
