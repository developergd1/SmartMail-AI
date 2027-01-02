import { Link } from "react-router-dom";

import { cn } from "@/utils/cn";

export type BrandMarkSize = "sm" | "md" | "lg" | "hero";

interface GrowthIndiaLogoProps {
  compact?: boolean;
  size?: BrandMarkSize;
  showSublabel?: boolean;
  framed?: boolean;
  className?: string;
}

const FULL_HEIGHT_CLASSES: Record<BrandMarkSize, string> = {
  sm: "h-7",
  md: "h-9",
  lg: "h-12 sm:h-14",
  hero: "h-16 sm:h-20",
};

const COMPACT_SIZE_CLASSES: Record<BrandMarkSize, string> = {
  sm: "h-7 w-7",
  md: "h-9 w-9",
  lg: "h-12 w-12",
  hero: "h-16 w-16",
};

export function GrowthIndiaLogo({
  compact = false,
  size = "md",
  showSublabel = false,
  framed = false,
  className,
}: GrowthIndiaLogoProps) {
  const img = (
    <img
      src={
        compact
          ? "/assets/growth-india-mark.png"
          : "/assets/growth-india-logo.png"
      }
      alt="Growth India"
      className={cn(
        "w-auto shrink-0 object-contain select-none transition-transform duration-150",
        compact ? COMPACT_SIZE_CLASSES[size] : FULL_HEIGHT_CLASSES[size]
      )}
      draggable={false}
    />
  );

  const logoElement = framed ? (
    <span className="growth-logo-frame inline-flex items-center justify-center border border-[#0898A8]/25 bg-white px-3.5 py-2 shadow-sm">
      {img}
    </span>
  ) : (
    img
  );

  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      {logoElement}
      {!compact && showSublabel && (
        <span className="hidden items-center gap-2 border-l border-[#E81818]/50 pl-2.5 sm:inline-flex">
          <span className="text-[11px] font-medium uppercase tracking-[0.14em] text-white/90">
            SmartMail
          </span>
          <span className="font-mono-light text-[10px] font-medium uppercase tracking-[0.18em] text-[#0898A8]">
            AI
          </span>
        </span>
      )}
    </span>
  );
}

interface BrandMarkProps {
  to?: string;
  compact?: boolean;
  size?: BrandMarkSize;
  showSublabel?: boolean;
  framed?: boolean;
  className?: string;
}

export function BrandMark({
  to = "/",
  compact = false,
  size = "md",
  showSublabel = false,
  framed = false,
  className,
}: BrandMarkProps) {
  return (
    <Link
      to={to}
      className={cn(
        "inline-flex items-center transition-opacity hover:opacity-90",
        className
      )}
      aria-label="Growth India — SmartMail AI Home"
    >
      <GrowthIndiaLogo
        compact={compact}
        size={size}
        showSublabel={showSublabel}
        framed={framed}
      />
    </Link>
  );
}
