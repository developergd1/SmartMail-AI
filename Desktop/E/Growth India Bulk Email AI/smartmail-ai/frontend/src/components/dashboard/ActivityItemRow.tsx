import {
  Activity,
  FileEdit,
  FileUp,
  Inbox,
  MailCheck,
  Send,
  Sparkles,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { ActivityItem } from "@/types/dashboard";

interface ActivityItemRowProps {
  item: ActivityItem;
}

function getActivityIcon(activityType: string) {
  switch (activityType) {
    case "email_sent":
      return Send;
    case "email_received":
      return Inbox;
    case "draft_created":
      return FileEdit;
    case "email_account_connected":
      return MailCheck;
    case "document_uploaded":
      return FileUp;
    case "ai_email_generated":
      return Sparkles;
    default:
      return Activity;
  }
}

export function ActivityItemRow({ item }: ActivityItemRowProps) {
  const Icon = getActivityIcon(item.activity_type);
  const formattedTime = new Date(item.created_at).toLocaleString();

  return (
    <li className="flex flex-col justify-between gap-3 px-4 py-3.5 sm:flex-row sm:items-center">
      <div className="flex min-w-0 items-start gap-3">
        <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center border border-white/10 bg-[#18181B]">
          <Icon className="h-3.5 w-3.5 text-[#6366F1]" />
        </span>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="neutral">
              {item.activity_type.replace(/_/g, " ")}
            </Badge>
          </div>
          <p className="mt-1.5 text-sm font-light text-white/90">
            {item.description}
          </p>
        </div>
      </div>

      <span className="shrink-0 font-mono-light text-[11px] text-[#71717A]">
        {formattedTime}
      </span>
    </li>
  );
}
