export const AI_ASSISTANT_DEMO = {
  promptText: "Write a professional follow-up email...",
  processingLabel: "Generating response...",
  completedLabel: "Draft ready",
  generatedLines: [
    "Hello John,",
    "Thank you for your time...",
    "Looking forward to hearing from you.",
  ],
  // Steps: 0 prompt, 1 processing, 2 line1, 3 line2, 4 line3, 5 completed
  stepDurations: [950, 1050, 750, 750, 850, 1900] as const,
};

export const SMART_COMPOSITION_DEMO = {
  accountLabel: "Gmail · Connected",
  toLabel: "john@example.com",
  subjectLabel: "Project Update",
  bodyLines: [
    "Hi John, sharing the latest sprint",
    "milestones and updated timeline.",
  ],
  attachmentName: "project-report.pdf",
  readyLabel: "Ready for review",
  // Steps: 0 To, 1 Subject, 2 body, 3 attachment, 4 ready state
  stepDurations: [850, 850, 1100, 950, 2000] as const,
};

export const DOCUMENT_MANAGEMENT_DEMO = {
  fileName: "project-report.pdf",
  fileSize: "2.4 MB",
  validatingLabel: "Validating file...",
  storedLabel: "Securely stored",
  readyLabel: "Ready to attach",
  // Steps: 0 file selected (0%), 1 uploading (58%), 2 uploaded (100%), 3 validating, 4 stored + check
  stepDurations: [800, 850, 800, 1050, 2100] as const,
};

export interface TrackingStageItem {
  id: string;
  label: string;
  detail: string;
  timeLabel: string;
}

export const EMAIL_TRACKING_DEMO = {
  stages: [
    {
      id: "drafted",
      label: "Email drafted",
      detail: "Workspace draft saved",
      timeLabel: "09:40",
    },
    {
      id: "sent",
      label: "Email sent",
      detail: "Dispatched via sender",
      timeLabel: "09:42",
    },
    {
      id: "delivered",
      label: "Delivered",
      detail: "Accepted by mail server",
      timeLabel: "09:43",
    },
  ] satisfies TrackingStageItem[],
  // Steps: 0 drafted active, 1 sent active, 2 delivered active, 3 all completed pause
  stepDurations: [1000, 1000, 1100, 1900] as const,
};

export interface WorkflowStageConfig {
  id: "prompt-draft" | "ai-refinement" | "document-linking" | "multi-dispatch";
  code: string;
  shortTitle: string;
  subLabel: string;
}

export const WORKFLOW_STAGES: WorkflowStageConfig[] = [
  {
    id: "prompt-draft",
    code: "STAGE 01 // PROMPT & DRAFT",
    shortTitle: "Prompt & Draft",
    subLabel: "AI Generation",
  },
  {
    id: "ai-refinement",
    code: "STAGE 02 // AI REFINEMENT",
    shortTitle: "AI Refinement",
    subLabel: "Tone & Clarity",
  },
  {
    id: "document-linking",
    code: "STAGE 03 // DOCUMENT LINKING",
    shortTitle: "Document Linking",
    subLabel: "Workspace Files",
  },
  {
    id: "multi-dispatch",
    code: "STAGE 04 // MULTI-RECIPIENT DISPATCH",
    shortTitle: "Multi-Recipient Dispatch",
    subLabel: "Ready Queue",
  },
];

export const WORKFLOW_STAGE_CONTENT = {
  stageDurationMs: 3600,
  manualResumeIdleMs: 9000,
  promptDraft: {
    prompt: "Write a professional project update email.",
    processingLabel: "Synthesizing structured draft...",
    draftLines: [
      "Hello Team,",
      "Here is the latest project update covering Q4 milestones, attached review files, and next steps.",
    ],
    completeLabel: "Draft generated",
  },
  aiRefinement: {
    originalText:
      "Hey team, just wanted to send over the update on the project and files.",
    refinedText:
      "Hello Team, please find the structured project update along with the supporting documents below.",
    metrics: [
      { label: "Tone", value: "Professional" },
      { label: "Clarity", value: "Improved" },
      { label: "Grammar", value: "Refined" },
    ],
    completeLabel: "Refinement applied",
  },
  documentLinking: {
    files: [
      { name: "project-report.pdf", size: "2.4 MB", type: "PDF" },
      { name: "proposal.xlsx", size: "840 KB", type: "XLSX" },
      { name: "presentation.pptx", size: "5.1 MB", type: "PPTX" },
    ],
    validatingLabel: "Checking attachment metadata...",
    completeLabel: "3 workspace files linked",
  },
  multiDispatch: {
    recipients: [
      "john@example.com",
      "sarah@example.com",
      "team@example.com",
    ],
    senderAccount: "workspace@company.com",
    readinessLabel: "Recipient addresses validated",
    completeLabel: "Dispatch ready (illustrative preview)",
  },
};
