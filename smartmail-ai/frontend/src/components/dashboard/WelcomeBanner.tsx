import { Link } from "react-router-dom";
import { Calendar, RefreshCw, SquarePen } from "lucide-react";

import { Button } from "@/components/ui/button";

interface WelcomeBannerProps {
  userName: string;
  onRefresh: () => void;
  isRefreshing: boolean;
}

export function WelcomeBanner({
  userName,
  onRefresh,
  isRefreshing,
}: WelcomeBannerProps) {
  const formattedDate = new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  }).format(new Date());

  return (
    <section
      aria-label="Workspace welcome"
      className="flex flex-col justify-between gap-6 border border-white/10 bg-[#0F0F11] p-6 sm:flex-row sm:items-center sm:p-7"
    >
      <div className="space-y-1.5">
        <div className="inline-flex items-center gap-2 text-xs font-medium text-[#A1A1AA]">
          <Calendar className="h-3.5 w-3.5 text-[#0898A8]" />
          <span>{formattedDate}</span>
        </div>
        <h1 className="text-2xl font-medium tracking-tight text-white sm:text-3xl">
          Welcome back, {userName}
        </h1>
        <p className="text-sm font-normal text-[#D4D4D8]">
          Here&apos;s an overview of your email workspace.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="outline"
          size="default"
          onClick={onRefresh}
          disabled={isRefreshing}
          className="px-4"
        >
          <RefreshCw
            className={`h-4 w-4 ${isRefreshing ? "animate-spin" : ""}`}
          />
          Refresh
        </Button>

        <Button asChild variant="primary" size="default">
          <Link to="/compose">
            <SquarePen className="h-4 w-4" />
            Quick Compose
          </Link>
        </Button>
      </div>
    </section>
  );
}
