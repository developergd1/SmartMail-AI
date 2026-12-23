import { AIEmailAssistantAnimation } from "@/components/animations/AIEmailAssistantAnimation";
import { DocumentManagementAnimation } from "@/components/animations/DocumentManagementAnimation";
import { EmailActivityTrackingAnimation } from "@/components/animations/EmailActivityTrackingAnimation";
import { SmartEmailCompositionAnimation } from "@/components/animations/SmartEmailCompositionAnimation";
import type { FeatureItem } from "@/constants/landing";

export function FeatureAnimation({
  type,
}: {
  type: FeatureItem["animationKey"];
}) {
  switch (type) {
    case "assistant":
      return <AIEmailAssistantAnimation />;
    case "composition":
      return <SmartEmailCompositionAnimation />;
    case "documents":
      return <DocumentManagementAnimation />;
    case "tracking":
      return <EmailActivityTrackingAnimation />;
  }
}
