import type { ReactNode } from "react";

import { cn } from "@/utils/cn";

interface AlertProps {
  variant?: "error" | "success" | "info";
  children: ReactNode;
  className?: string;
}

export function Alert({ variant = "info", children, className }: AlertProps) {
  const styles = {
    error: "border-rose-500/40 bg-rose-500/10 text-rose-200",
    success: "border-emerald-500/40 bg-emerald-500/10 text-emerald-200",
    info: "border-[#6366F1]/40 bg-[#6366F1]/10 text-white",
  }[variant];

  return (
    <div
      role={variant === "error" ? "alert" : "status"}
      className={cn("border px-4 py-3 text-xs font-light leading-relaxed", styles, className)}
    >
      {children}
    </div>
  );
}
