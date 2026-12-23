import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";

import { ConnectionStatusBar } from "@/components/common/ConnectionStatusBar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface ShellPlaceholderProps {
  sectionCode: string;
  title: string;
  description: string;
  plannedCapabilities: string[];
}

export function ShellPlaceholder({
  sectionCode,
  title,
  description,
  plannedCapabilities,
}: ShellPlaceholderProps) {
  return (
    <div className="space-y-8">
      <div className="border-b border-white/10 pb-6">
        <Badge variant="accent" className="mb-4">
          {sectionCode} // Phase 1 Shell
        </Badge>
        <h1 className="text-2xl font-light tracking-tight text-white sm:text-3xl">
          {title}
        </h1>
        <p className="mt-2 max-w-2xl text-sm font-light text-[#71717A]">
          {description}
        </p>
      </div>

      <ConnectionStatusBar />

      <div className="border border-white/10 bg-[#0F0F11] p-6">
        <p className="font-mono-light text-[11px] uppercase tracking-[0.18em] text-[#71717A]">
          Module Integration Readiness
        </p>
        <ul className="mt-4 divide-y divide-white/[0.06] border-t border-white/[0.06]">
          {plannedCapabilities.map((item, idx) => (
            <li
              key={item}
              className="flex items-start gap-4 py-3.5 text-sm font-light text-white/90"
            >
              <span className="font-mono-light text-xs text-[#6366F1]">
                0{idx + 1}
              </span>
              <span>{item}</span>
            </li>
          ))}
        </ul>

        <div className="mt-6 flex flex-wrap gap-3 border-t border-white/[0.06] pt-6">
          <Button asChild variant="outline" size="sm">
            <Link to="/">
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Landing Page
            </Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
