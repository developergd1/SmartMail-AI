import { Clock, RefreshCw } from "lucide-react";

import { ActivityItemRow } from "@/components/dashboard/ActivityItemRow";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { RecentActivityData } from "@/types/dashboard";

interface RecentActivitySectionProps {
  activity: RecentActivityData | null;
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
  onPageChange: (offset: number) => void;
}

export function RecentActivitySection({
  activity,
  isLoading,
  error,
  onRetry,
  onPageChange,
}: RecentActivitySectionProps) {
  const hasPrev = Boolean(activity && activity.offset > 0);
  const hasNext = Boolean(
    activity && activity.offset + activity.limit < activity.total
  );

  return (
    <section
      aria-label="Recent activity"
      className="flex flex-col border border-white/10 bg-[#0F0F11] p-6"
    >
      <div className="border-b border-white/[0.06] pb-4">
        <h2 className="text-lg font-medium text-white">Recent Activity</h2>
        <p className="mt-1 text-sm font-normal text-[#A1A1AA]">
          Recent actions across your workspace.
        </p>
      </div>

      {isLoading && (
        <div className="mt-5 space-y-3" data-testid="activity-skeleton">
          <div className="h-14 w-full animate-pulse bg-white/[0.06]" />
          <div className="h-14 w-full animate-pulse bg-white/[0.06]" />
        </div>
      )}

      {!isLoading && error && (
        <Alert
          variant="error"
          className="mt-5 flex flex-col justify-between gap-3 sm:flex-row sm:items-center"
        >
          <span>{error}</span>
          <Button type="button" variant="outline" size="sm" onClick={onRetry}>
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </Button>
        </Alert>
      )}

      {!isLoading && !error && activity && activity.items.length === 0 && (
        <div className="mt-5 border border-white/[0.06] bg-[#0A0A0A] p-6 text-center">
          <div className="mx-auto flex h-10 w-10 items-center justify-center border border-white/10 bg-[#18181B]">
            <Clock className="h-4 w-4 text-[#71717A]" />
          </div>
          <p className="mt-4 text-sm font-normal text-white">
            No workspace activity yet.
          </p>
          <p className="mx-auto mt-1.5 max-w-md text-xs font-light text-[#71717A]">
            Events such as connected email accounts, AI drafts, document
            uploads, and sent messages will appear here as they occur.
          </p>
        </div>
      )}

      {!isLoading && !error && activity && activity.items.length > 0 && (
        <>
          <div
            data-testid="recent-activity-scroll"
            className="mt-4 max-h-[340px] overflow-y-auto border border-white/[0.06] bg-[#0A0A0A]"
          >
            <ul className="divide-y divide-white/[0.06]">
              {activity.items.map((item) => (
                <ActivityItemRow key={item.id} item={item} />
              ))}
            </ul>
          </div>

          {activity.total > activity.limit && (
            <div className="mt-4 flex items-center justify-between text-xs font-normal text-[#A1A1AA]">
              <span>
                Showing {activity.offset + 1}–
                {Math.min(activity.offset + activity.items.length, activity.total)}{" "}
                of {activity.total}
              </span>
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!hasPrev}
                  onClick={() =>
                    onPageChange(Math.max(0, activity.offset - activity.limit))
                  }
                >
                  Previous
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!hasNext}
                  onClick={() => onPageChange(activity.offset + activity.limit)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
