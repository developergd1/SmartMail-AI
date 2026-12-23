import type { ReactNode } from "react";

import { useInView } from "@/hooks/useInView";
import { cn } from "@/utils/cn";

interface RevealBlockProps {
  children: ReactNode;
  className?: string;
}

export function RevealBlock({ children, className }: RevealBlockProps) {
  const { ref, isInView } = useInView<HTMLDivElement>({
    threshold: 0.1,
    once: true,
  });

  return (
    <div
      ref={ref}
      className={cn("reveal-block", isInView && "is-visible", className)}
    >
      {children}
    </div>
  );
}
