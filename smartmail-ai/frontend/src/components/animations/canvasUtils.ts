import { useEffect, useRef } from "react";

import { useReducedMotion } from "@/hooks/useReducedMotion";

export interface CanvasDrawContext {
  ctx: CanvasRenderingContext2D;
  width: number;
  height: number;
  timeSeconds: number;
}

export function fitCanvasToContainer(
  canvas: HTMLCanvasElement,
  container: HTMLElement
): { width: number; height: number; dpr: number } {
  const rect = container.getBoundingClientRect();
  const width = Math.max(1, Math.floor(rect.width));
  const height = Math.max(1, Math.floor(rect.height));
  const dpr = Math.min(window.devicePixelRatio || 1, 2);

  const targetWidth = Math.floor(width * dpr);
  const targetHeight = Math.floor(height * dpr);

  if (canvas.width !== targetWidth || canvas.height !== targetHeight) {
    canvas.width = targetWidth;
    canvas.height = targetHeight;
  }

  return { width, height, dpr };
}

export function useCanvas2DAnimation(
  draw: (params: CanvasDrawContext) => void
) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) {
      return;
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return;
    }

    let animationFrameId: number | null = null;
    let isVisible = true;
    let dimensions = fitCanvasToContainer(canvas, container);

    const renderFrame = (timeMs: number) => {
      ctx.save();
      ctx.setTransform(dimensions.dpr, 0, 0, dimensions.dpr, 0, 0);
      ctx.clearRect(0, 0, dimensions.width, dimensions.height);
      draw({
        ctx,
        width: dimensions.width,
        height: dimensions.height,
        timeSeconds: timeMs * 0.001,
      });
      ctx.restore();
    };

    const startLoop = () => {
      if (animationFrameId !== null || reducedMotion || !isVisible) {
        return;
      }
      const tick = (now: number) => {
        if (!isVisible || reducedMotion) {
          animationFrameId = null;
          return;
        }
        renderFrame(now);
        animationFrameId = window.requestAnimationFrame(tick);
      };
      animationFrameId = window.requestAnimationFrame(tick);
    };

    const stopLoop = () => {
      if (animationFrameId !== null) {
        window.cancelAnimationFrame(animationFrameId);
        animationFrameId = null;
      }
    };

    const resizeObserver =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => {
            dimensions = fitCanvasToContainer(canvas, container);
            renderFrame(reducedMotion ? 1200 : performance.now());
          })
        : null;
    resizeObserver?.observe(container);

    const intersectionObserver =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(
            ([entry]) => {
              isVisible = entry.isIntersecting;
              if (isVisible) {
                if (reducedMotion) {
                  renderFrame(1200);
                } else {
                  startLoop();
                }
              } else {
                stopLoop();
              }
            },
            { threshold: 0.05 }
          )
        : null;
    intersectionObserver?.observe(container);

    renderFrame(1200);
    if (!reducedMotion) {
      startLoop();
    }

    return () => {
      stopLoop();
      resizeObserver?.disconnect();
      intersectionObserver?.disconnect();
    };
  }, [draw, reducedMotion]);

  return { containerRef, canvasRef };
}
