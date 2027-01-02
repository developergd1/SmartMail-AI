import type { HTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/utils/cn";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 border px-2.5 py-1 text-xs font-medium tracking-wide",
  {
    variants: {
      variant: {
        neutral: "border-white/15 bg-[#0F0F11] text-[#D4D4D8]",
        accent: "border-[#0898A8]/55 bg-[#0898A8]/12 text-[#0CAEC0]",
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
