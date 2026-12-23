import type { HTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/utils/cn";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 border px-2.5 py-1 font-mono-light text-[11px] uppercase tracking-[0.16em]",
  {
    variants: {
      variant: {
        neutral: "border-white/10 bg-[#0F0F11] text-[#71717A]",
        accent: "border-[#6366F1]/50 bg-[#6366F1]/10 text-white",
        ok: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
        error: "border-rose-500/40 bg-rose-500/10 text-rose-300",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps
  extends HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}
