import { useEffect, useState } from "react";

import { useInView } from "@/hooks/useInView";
import { useReducedMotion } from "@/hooks/useReducedMotion";

interface UseAnimationCycleOptions {
  /** Duration in ms for each step index 0..stepDurations.length - 1 */
  stepDurations: readonly number[];
  /** Index shown immediately when prefers-reduced-motion is active */
  reducedMotionStep?: number;
  /** External pause flag (e.g. manual interaction) */
  paused?: boolean;
  /** IntersectionObserver threshold */
  threshold?: number;
}

export function useAnimationCycle<T extends HTMLElement = HTMLDivElement>({
  stepDurations,
  reducedMotionStep,
  paused = false,
  threshold = 0.18,
}: UseAnimationCycleOptions) {
  const reducedMotion = useReducedMotion();
  const { ref, isInView } = useInView<T>({ threshold, once: false });
  const finalStep = reducedMotionStep ?? Math.max(0, stepDurations.length - 1);
  const [step, setStep] = useState<number>(reducedMotion ? finalStep : 0);

  useEffect(() => {
    if (reducedMotion) {
      setStep(finalStep);
      return;
    }
    if (!isInView || paused || stepDurations.length === 0) {
      return;
    }

    const duration = stepDurations[step] ?? stepDurations[0];
    const timerId = window.setTimeout(() => {
      setStep((prev) => (prev + 1) % stepDurations.length);
    }, duration);

    return () => {
      window.clearTimeout(timerId);
    };
  }, [step, stepDurations, reducedMotion, isInView, paused, finalStep]);

  return {
    ref,
    step: reducedMotion ? finalStep : step,
    setStep,
    isInView,
    reducedMotion,
  };
}
