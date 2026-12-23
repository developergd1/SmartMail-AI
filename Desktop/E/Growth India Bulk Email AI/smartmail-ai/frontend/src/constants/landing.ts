export interface FeatureItem {
  index: string;
  title: string;
  description: string;
  animationKey: "assistant" | "composition" | "documents" | "tracking";
}

export interface CapabilityItem {
  code: string;
  title: string;
  detail: string;
}

export interface FaqItem {
  question: string;
  answer: string;
}

export const PLATFORM_FEATURES: FeatureItem[] = [
  {
    index: "01",
    title: "AI Email Assistant",
    description:
      "Generate, rewrite and improve professional emails using AI.",
    animationKey: "assistant",
  },
  {
    index: "02",
    title: "Smart Email Composition",
    description:
      "Compose and manage emails with multiple recipients and connected email accounts.",
    animationKey: "composition",
  },
  {
    index: "03",
    title: "Document Management",
    description:
      "Upload, organize and attach documents to emails from one workspace.",
    animationKey: "documents",
  },
  {
    index: "04",
    title: "Email Activity Tracking",
    description:
      "Review email activity, sending history and available delivery statuses.",
    animationKey: "tracking",
  },
];

export const PLATFORM_CAPABILITIES: CapabilityItem[] = [
  {
    code: "CAP // 01",
    title: "AI-Assisted Writing",
    detail:
      "Structured drafting, tone refinement, and clarity improvements inside your workspace.",
  },
  {
    code: "CAP // 02",
    title: "Multi-Company Workspace",
    detail:
      "Isolated company environments keeping users, documents, and mail logs strictly separated.",
  },
  {
    code: "CAP // 03",
    title: "Document Attachments",
    detail:
      "Centralized company files ready to attach directly to outgoing single or multi-recipient mail.",
  },
  {
    code: "CAP // 04",
    title: "Connected Email Accounts",
    detail:
      "Designed for Gmail, Outlook via Microsoft Graph, and custom SMTP sender configurations.",
  },
];

export const FAQ_ITEMS: FaqItem[] = [
  {
    question: "What is SmartMail AI?",
    answer:
      "SmartMail AI is a multi-tenant AI-powered email workspace built for organizations to draft, refine, organize documents, and manage outgoing communication from a single platform.",
  },
  {
    question: "How does the AI Email Assistant work?",
    answer:
      "The assistant helps teams generate structured email drafts from brief prompts and rewrite existing messages for clarity, tone, and professionalism before sending.",
  },
  {
    question: "Can I connect my Gmail or Outlook account?",
    answer:
      "Yes, the SmartMail AI architecture is designed to support Gmail API, Microsoft Graph API for Outlook, and standard SMTP providers in upcoming integration phases.",
  },
  {
    question: "Can I attach documents to emails?",
    answer:
      "Teams will be able to upload and organize company documents within their workspace and attach them directly when composing outgoing emails.",
  },
  {
    question: "Is company data isolated?",
    answer:
      "Yes. Every organization operates within an isolated multi-tenant workspace boundary covering its own users, connected accounts, documents, and email records.",
  },
  {
    question: "Can multiple employees use one company workspace?",
    answer:
      "Yes. A single company workspace is structured to support multiple team members collaborating within shared organizational boundaries.",
  },
];
