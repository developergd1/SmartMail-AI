import { Label } from "@/components/ui/label";
import { cn } from "@/utils/cn";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function parseRecipientInput(raw: string): {
  valid: string[];
  invalid: string[];
} {
  const parts = raw
    .split(/[,;\n]+/)
    .map((item) => item.trim().toLowerCase())
    .filter(Boolean);

  const valid: string[] = [];
  const invalid: string[] = [];
  const seen = new Set<string>();

  for (const part of parts) {
    if (!EMAIL_PATTERN.test(part)) {
      invalid.push(part);
      continue;
    }
    if (!seen.has(part)) {
      seen.add(part);
      valid.push(part);
    }
  }

  return { valid, invalid };
}

interface RecipientInputProps {
  id: string;
  label: string;
  value: string;
  placeholder: string;
  onChange: (value: string) => void;
  inputClassName?: string;
}

export function RecipientInput({
  id,
  label,
  value,
  placeholder,
  onChange,
  inputClassName,
}: RecipientInputProps) {
  const parsed = parseRecipientInput(value);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Label htmlFor={id}>{label}</Label>
        {parsed.valid.length > 0 && (
          <span className="shrink-0 font-mono-light text-[11px] text-[#A1A1AA]">
            {parsed.valid.length} recipient{parsed.valid.length === 1 ? "" : "s"}
          </span>
        )}
      </div>
      <input
        id={id}
        type="text"
        inputMode="email"
        autoComplete="off"
        autoCorrect="off"
        autoCapitalize="none"
        spellCheck={false}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className={cn(
          "h-11 w-full min-w-0 border border-white/15 bg-[#0A0A0A] px-3.5 text-sm font-normal text-white placeholder:text-white/30 transition-colors focus:border-[#6366F1] focus:outline-none",
          inputClassName
        )}
      />
      {parsed.invalid.length > 0 && (
        <p className="text-xs text-red-400">
          Invalid email format: {parsed.invalid.join(", ")}
        </p>
      )}
    </div>
  );
}
