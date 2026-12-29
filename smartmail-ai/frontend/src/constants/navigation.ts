import type { NavLinkItem, WorkspaceNavItem } from "@/types/navigation";

export const PUBLIC_NAV_LINKS: NavLinkItem[] = [
  { label: "Product", href: "#product", isSection: true },
  { label: "Features", href: "#features", isSection: true },
  { label: "How It Works", href: "#how-it-works", isSection: true },
  { label: "About", href: "#about", isSection: true },
];

export const WORKSPACE_NAV_ITEMS: WorkspaceNavItem[] = [
  { label: "Dashboard", to: "/dashboard", icon: "dashboard" },
  { label: "Compose Email", to: "/compose", icon: "compose" },
  { label: "Documents", to: "/documents", icon: "documents" },
  { label: "Email History", to: "/history", icon: "history" },
  { label: "Settings", to: "/settings", icon: "settings" },
];

export const ADMIN_NAV_ITEMS: WorkspaceNavItem[] = [
  {
    label: "Approvals & Users",
    to: "/admin/users",
    icon: "admin",
    superAdminOnly: true,
  },
  {
    label: "User Activity",
    to: "/admin/activity",
    icon: "history",
    superAdminOnly: true,
  },
];

export const ROUTE_TITLES: Record<string, string> = {
  "/dashboard": "Dashboard",
  "/compose": "Compose Email",
  "/documents": "Documents",
  "/history": "Email History",
  "/settings": "Email Accounts",
  "/settings/email-accounts": "Email Accounts",
  "/profile": "User Profile",
  "/admin/users": "Platform Admin Console",
  "/admin/activity": "User Activity Monitor",
};
