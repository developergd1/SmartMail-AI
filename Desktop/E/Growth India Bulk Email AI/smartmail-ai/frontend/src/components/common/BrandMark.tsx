import { Link } from "react-router-dom";

interface BrandMarkProps {
  to?: string;
  compact?: boolean;
}

export function BrandMark({ to = "/", compact = false }: BrandMarkProps) {
  return (
    <Link
      to={to}
      className="inline-flex items-center gap-3 text-white transition-opacity hover:opacity-90"
      aria-label="SmartMail AI Home"
    >
      <span
        className="flex h-7 w-7 items-center justify-center border border-white/15 bg-[#0F0F11]"
        aria-hidden="true"
      >
        <svg
          width="15"
          height="15"
          viewBox="0 0 24 24"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <rect
            x="2"
            y="4"
            width="20"
            height="16"
            stroke="#FFFFFF"
            strokeWidth="1.5"
          />
          <path d="M2 5L12 13L22 5" stroke="#6366F1" strokeWidth="1.75" />
        </svg>
      </span>
      {!compact && (
        <span className="flex items-baseline gap-2">
          <span className="text-sm font-normal tracking-[0.14em] uppercase text-white">
            SmartMail
          </span>
          <span className="font-mono-light text-[11px] tracking-[0.18em] uppercase text-[#6366F1]">
            AI
          </span>
        </span>
      )}
    </Link>
  );
}
