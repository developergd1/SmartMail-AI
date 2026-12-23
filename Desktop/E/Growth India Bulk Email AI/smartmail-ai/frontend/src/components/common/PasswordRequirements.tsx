import { Check, Circle } from "lucide-react";

import { cn } from "@/utils/cn";
import { getPasswordChecks } from "@/utils/validation";

interface PasswordRequirementsProps {
  password: string;
  confirmPassword?: string;
}

export function PasswordRequirements({
  password,
  confirmPassword,
}: PasswordRequirementsProps) {
  const checks = getPasswordChecks(password);
  const metCount = checks.filter((item) => item.met).length;

  const strength =
    password.length === 0
      ? { label: "Not entered", color: "text-[#71717A]", barClass: "w-0 bg-white/20" }
      : metCount <= 2
        ? { label: "Weak", color: "text-rose-400", barClass: "w-1/3 bg-rose-500" }
        : metCount < 5
          ? { label: "Medium", color: "text-amber-300", barClass: "w-2/3 bg-amber-400" }
          : { label: "Strong", color: "text-emerald-400", barClass: "w-full bg-emerald-400" };

  const showMatch = typeof confirmPassword === "string" && confirmPassword.length > 0;
  const matches = showMatch && password === confirmPassword;

  return (
    <div
      aria-live="polite"
      className="border border-white/10 bg-[#0A0A0A] p-3.5 text-xs font-light"
    >
      <div className="flex items-center justify-between gap-3">
        <span className="font-mono-light text-[10px] uppercase tracking-[0.16em] text-[#71717A]">
          Password Security Note
        </span>
        <span className={cn("font-mono-light text-[11px] uppercase", strength.color)}>
          {strength.label}
        </span>
      </div>

      <div className="mt-2 h-1 w-full bg-white/[0.06]">
        <div
          className={cn("h-full transition-all duration-200", strength.barClass)}
        />
      </div>

      <ul className="mt-3 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
        {checks.map((rule) => (
          <li
            key={rule.id}
            className={cn(
              "flex items-center gap-2 transition-colors",
              rule.met ? "text-emerald-300" : "text-[#A1A1AA]"
            )}
          >
            {rule.met ? (
              <Check className="h-3.5 w-3.5 shrink-0 text-emerald-400" aria-hidden="true" />
            ) : (
              <Circle className="h-3 w-3 shrink-0 text-[#71717A]" aria-hidden="true" />
            )}
            <span>{rule.label}</span>
          </li>
        ))}
        {showMatch && (
          <li
            className={cn(
              "flex items-center gap-2 transition-colors",
              matches ? "text-emerald-300" : "text-rose-300"
            )}
          >
            {matches ? (
              <Check className="h-3.5 w-3.5 shrink-0 text-emerald-400" aria-hidden="true" />
            ) : (
              <Circle className="h-3 w-3 shrink-0 text-rose-400" aria-hidden="true" />
            )}
            <span>
              {matches ? "Passwords match" : "Passwords do not match"}
            </span>
          </li>
        )}
      </ul>
    </div>
  );
}
