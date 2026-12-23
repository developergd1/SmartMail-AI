export type WorkspaceIconKey =
  | "dashboard"
  | "assistant"
  | "compose"
  | "documents"
  | "history"
  | "settings"
  | "admin"
  | "profile";

export interface NavLinkItem {
  label: string;
  href: string;
  isSection?: boolean;
}

export interface WorkspaceNavItem {
  label: string;
  to: string;
  icon: WorkspaceIconKey;
  superAdminOnly?: boolean;
}
