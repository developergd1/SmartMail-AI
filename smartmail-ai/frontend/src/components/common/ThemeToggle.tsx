import { Moon, Sun } from "lucide-react";

import { useTheme } from "@/contexts/ThemeContext";
import { cn } from "@/utils/cn";

interface ThemeToggleProps {
  className?: string;
}

export function ThemeToggle({ className }: ThemeToggleProps) {
  const { theme, toggleTheme } = useTheme();
  const isLight = theme === "light";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={isLight ? "Switch to dark theme" : "Switch to light theme"}
      title={isLight ? "Switch to Dark Mode" : "Switch to Light Mode"}
      className={cn(
        "inline-flex h-9 items-center gap-2 border border-white/15 bg-[#0F0F11] px-3 text-xs font-medium text-white transition-colors hover:border-[#0898A8]",
        className
      )}
    >
      {isLight ? (
        <>
          <Moon className="h-3.5 w-3.5 text-[#0898A8]" />
          <span>Dark</span>
        </>
      ) : (
        <>
          <Sun className="h-3.5 w-3.5 text-[#E8A818]" />
          <span>Light</span>
        </>
      )}
    </button>
  );
}
