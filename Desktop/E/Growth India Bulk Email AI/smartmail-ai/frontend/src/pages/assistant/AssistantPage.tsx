import { ShellPlaceholder } from "@/components/common/ShellPlaceholder";

export function AssistantPage() {
  return (
    <ShellPlaceholder
      sectionCode="02 // AI ASSISTANT"
      title="AI Email Assistant"
      description="Workspace shell reserved for LangChain and Gemini LLM email generation, rewriting, and tone improvement workflows in a future phase."
      plannedCapabilities={[
        "Generate structured professional emails from concise prompts",
        "Rewrite and polish existing drafts for clarity and tone",
        "Insert workspace context without leaving the editor",
      ]}
    />
  );
}
