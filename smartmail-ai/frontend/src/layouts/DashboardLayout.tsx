import { useEffect, useRef, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  ChevronDown,
  FileText,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Shield,
  Sparkles,
  SquarePen,
  User,
  X,
} from "lucide-react";

import { AiAssistantDrawer } from "@/components/assistant/AiAssistantDrawer";
import { BrandMark } from "@/components/common/BrandMark";
import { ThemeToggle } from "@/components/common/ThemeToggle";
import { Badge } from "@/components/ui/badge";
import {
  ADMIN_NAV_ITEMS,
  ROUTE_TITLES,
  WORKSPACE_NAV_ITEMS,
} from "@/constants/navigation";
import { useAiAssistant } from "@/contexts/AiAssistantContext";
import { useAuth } from "@/contexts/AuthContext";
import type { WorkspaceIconKey } from "@/types/navigation";
import { cn } from "@/utils/cn";

interface DashboardLayoutProps {
  children: ReactNode;
}

function NavIcon({
  icon,
  className,
}: {
  icon: WorkspaceIconKey;
  className?: string;
}) {
  switch (icon) {
    case "dashboard":
      return <LayoutDashboard className={className} />;
    case "compose":
      return <SquarePen className={className} />;
    case "documents":
      return <FileText className={className} />;
    case "history":
      return <History className={className} />;
    case "settings":
      return <Settings className={className} />;
    case "admin":
      return <Shield className={className} />;
    case "profile":
      return <User className={className} />;
  }
}

export function DashboardLayout({ children }: DashboardLayoutProps) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const profileMenuRef = useRef<HTMLDivElement | null>(null);

  const { user, workspace, isSuperAdmin, logout } = useAuth();
  const { openDrawer } = useAiAssistant();
  const location = useLocation();
  const navigate = useNavigate();

  const normalizedPath =
    location.pathname.length > 1
      ? location.pathname.replace(/\/+$/, "") || "/"
      : location.pathname;
  const pageTitle = ROUTE_TITLES[normalizedPath] ?? "Workspace";

  const visibleNavItems = isSuperAdmin ? ADMIN_NAV_ITEMS : WORKSPACE_NAV_ITEMS;

  useEffect(() => {
    setMobileDrawerOpen(false);
    setProfileMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const handleOutsideClick = (event: MouseEvent) => {
      if (
        profileMenuRef.current &&
        !profileMenuRef.current.contains(event.target as Node)
      ) {
        setProfileMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  const handleLogout = async () => {
    await logout();
    navigate(isSuperAdmin ? "/admin/login" : "/login", { replace: true });
  };

  const renderPrimaryNav = (collapsed: boolean) =>
    visibleNavItems.map((item) => (
      <NavLink
        key={item.to}
        to={item.to}
        title={collapsed ? item.label : undefined}
        className={({ isActive }) =>
          cn(
            "flex items-center gap-3 border px-3.5 py-2.5 text-[15px] font-medium transition-colors",
            collapsed ? "justify-center" : "",
            isActive
              ? "border-[#0898A8] bg-[#18181B] text-white"
              : "border-transparent text-[#D4D4D8] hover:border-white/10 hover:bg-white/[0.02] hover:text-white"
          )
        }
      >
        <NavIcon icon={item.icon} className="h-4 w-4 shrink-0 text-[#0898A8]" />
        {!collapsed && <span className="truncate">{item.label}</span>}
      </NavLink>
    ));

  const renderBottomNav = (collapsed: boolean) => (
    <div className="space-y-1 border-t border-white/10 p-3">
      {!isSuperAdmin && (
        <NavLink
          to="/profile"
          title={collapsed ? "User Profile" : undefined}
          className={({ isActive }) =>
            cn(
              "flex items-center gap-3 border px-3.5 py-2.5 text-[15px] font-medium transition-colors",
              collapsed ? "justify-center" : "",
              isActive
                ? "border-[#0898A8] bg-[#18181B] text-white"
                : "border-transparent text-[#D4D4D8] hover:border-white/10 hover:bg-white/[0.02] hover:text-white"
            )
          }
        >
          <User className="h-4 w-4 shrink-0 text-[#A1A1AA]" />
          {!collapsed && <span>User Profile</span>}
        </NavLink>
      )}

      <button
        type="button"
        onClick={() => void handleLogout()}
        title={collapsed ? "Logout" : undefined}
        className={cn(
          "flex w-full items-center gap-3 border border-transparent px-3 py-2.5 text-sm font-light text-rose-300 transition-colors hover:border-rose-500/30 hover:bg-rose-500/10 hover:text-rose-200",
          collapsed ? "justify-center" : ""
        )}
      >
        <LogOut className="h-4 w-4 shrink-0" />
        {!collapsed && <span>Logout</span>}
      </button>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#0A0A0A] text-white">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden shrink-0 flex-col border-r border-white/10 bg-[#0F0F11] transition-[width] duration-200 lg:flex",
          sidebarCollapsed ? "w-20" : "w-64"
        )}
      >
        <div
          className={cn(
            "flex h-16 items-center border-b border-white/10 px-4",
            sidebarCollapsed ? "justify-center" : "justify-between"
          )}
        >
          <BrandMark
            to={isSuperAdmin ? "/admin/users" : "/dashboard"}
            compact={sidebarCollapsed}
          />
          {!sidebarCollapsed && (
            <button
              type="button"
              onClick={() => setSidebarCollapsed(true)}
              className="p-1.5 text-[#71717A] transition-colors hover:text-white"
              aria-label="Collapse sidebar"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        {sidebarCollapsed && (
          <div className="flex justify-center border-b border-white/[0.06] py-2">
            <button
              type="button"
              onClick={() => setSidebarCollapsed(false)}
              className="p-1.5 text-[#71717A] transition-colors hover:text-white"
              aria-label="Expand sidebar"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          </div>
        )}

        {!sidebarCollapsed && (
          <div className="border-b border-white/[0.06] px-4 py-3.5">
            <p className="text-xs font-medium uppercase tracking-wider text-[#A1A1AA]">
              {isSuperAdmin ? "Platform Administration" : "Workspace"}
            </p>
            <p className="mt-1 truncate text-sm font-medium text-white">
              {isSuperAdmin
                ? "Admin Control Panel"
                : workspace?.workspace_name ?? "Personal Workspace"}
            </p>
            {isSuperAdmin && (
              <Badge variant="accent" className="mt-2">
                Super Admin
              </Badge>
            )}
          </div>
        )}

        <nav
          className="flex-1 space-y-1 p-3"
          aria-label="Workspace navigation"
        >
          {renderPrimaryNav(sidebarCollapsed)}
        </nav>

        {renderBottomNav(sidebarCollapsed)}
      </aside>

      {/* Mobile Drawer Overlay */}
      {mobileDrawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/75"
            onClick={() => setMobileDrawerOpen(false)}
          />
          <aside className="relative z-10 flex w-72 max-w-[82vw] flex-col border-r border-white/10 bg-[#0F0F11]">
            <div className="flex h-16 items-center justify-between border-b border-white/10 px-5">
              <BrandMark to={isSuperAdmin ? "/admin/users" : "/dashboard"} />
              <button
                type="button"
                onClick={() => setMobileDrawerOpen(false)}
                className="p-1.5 text-[#71717A] hover:text-white"
                aria-label="Close navigation drawer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="border-b border-white/[0.06] px-5 py-3">
              <p className="truncate text-xs text-white">
                {isSuperAdmin
                  ? "Admin Control Panel"
                  : workspace?.workspace_name ?? "Personal Workspace"}
              </p>
              <p className="truncate font-mono-light text-[11px] text-[#71717A]">
                {isSuperAdmin ? "Platform Super Admin" : user?.full_name}
              </p>
            </div>
            <nav
              className="flex-1 space-y-1 p-3"
              aria-label="Mobile workspace navigation"
            >
              {renderPrimaryNav(false)}
            </nav>
            {renderBottomNav(false)}
          </aside>
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between gap-2 border-b border-white/10 bg-[#0A0A0A] px-3 sm:gap-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileDrawerOpen(true)}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center border border-white/10 text-white hover:border-[#0898A8] lg:hidden"
              aria-label="Open navigation drawer"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <h2 className="truncate text-lg font-semibold text-white">
                {pageTitle}
              </h2>
              <p className="hidden truncate text-sm font-normal text-[#A1A1AA] sm:block">
                {isSuperAdmin
                  ? "Platform Super Admin Session"
                  : `Welcome, ${user?.full_name ?? "User"}`}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <ThemeToggle />

            <div className="relative" ref={profileMenuRef}>
              <button
                type="button"
                onClick={() => setProfileMenuOpen((prev) => !prev)}
                aria-expanded={profileMenuOpen}
                aria-haspopup="menu"
                className="flex items-center gap-2.5 border border-white/10 bg-[#0F0F11] px-3 py-1.5 text-left transition-colors hover:border-[#0898A8]/60"
              >
                <span className="flex h-6 w-6 items-center justify-center border border-[#0898A8]/40 bg-[#18181B] text-[11px] font-medium text-[#0898A8]">
                  {isSuperAdmin
                    ? "A"
                    : (user?.full_name?.charAt(0) ?? "U").toUpperCase()}
                </span>
                <span className="hidden max-w-[140px] truncate text-xs font-normal text-white sm:inline">
                  {isSuperAdmin ? "Super Admin" : user?.full_name}
                </span>
                <ChevronDown className="h-3.5 w-3.5 text-[#71717A]" />
              </button>

              {profileMenuOpen && (
                <div
                  role="menu"
                  className="absolute right-0 z-30 mt-2 w-60 border border-white/10 bg-[#0F0F11] p-2"
                >
                  <div className="border-b border-white/[0.06] px-3 py-2">
                    <p className="truncate text-xs font-normal text-white">
                      {isSuperAdmin ? "Platform Super Admin" : user?.full_name}
                    </p>
                    <p className="truncate font-mono-light text-[11px] text-[#71717A]">
                      {user?.email}
                    </p>
                  </div>
                  {!isSuperAdmin && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setProfileMenuOpen(false);
                        navigate("/profile");
                      }}
                      className="mt-1 flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs font-light text-[#A1A1AA] transition-colors hover:bg-white/[0.04] hover:text-white"
                    >
                      <User className="h-3.5 w-3.5" />
                      User Profile
                    </button>
                  )}
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => void handleLogout()}
                    className="mt-1 flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs font-light text-rose-300 transition-colors hover:bg-rose-500/10 hover:text-rose-200"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Logout
                  </button>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => void handleLogout()}
              className="hidden h-9 items-center gap-1.5 border border-white/15 px-3 text-xs font-medium text-[#D4D4D8] transition-colors hover:border-white/30 hover:text-white sm:inline-flex"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-3 py-4 pb-24 sm:px-6 sm:py-6 sm:pb-24 lg:px-8 lg:pb-8">
          {children}
        </main>
      </div>

      {/* Floating Circular AI Email Assistant Button (Workspace Users Only) */}
      {!isSuperAdmin && (
        <>
          <button
            type="button"
            onClick={openDrawer}
            aria-label="Open AI Email Assistant"
            title="AI Email Assistant — Generate & Send"
            style={{ borderRadius: "9999px" }}
            className="fixed bottom-4 right-4 z-40 flex h-12 w-12 items-center justify-center border border-[#0898A8] bg-[#0898A8] text-white shadow-lg shadow-[#0898A8]/30 transition-transform hover:scale-105 hover:bg-[#0A7F8D] active:scale-95 sm:bottom-6 sm:right-6 sm:h-14 sm:w-14"
          >
            <Sparkles className="h-6 w-6" />
          </button>

          <AiAssistantDrawer />
        </>
      )}
    </div>
  );
}
