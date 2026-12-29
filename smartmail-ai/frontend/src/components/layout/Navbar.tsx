import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Menu, X } from "lucide-react";

import { BrandMark } from "@/components/common/BrandMark";
import { ThemeToggle } from "@/components/common/ThemeToggle";
import { Button } from "@/components/ui/button";
import { PUBLIC_NAV_LINKS } from "@/constants/navigation";
import { useAuth } from "@/contexts/AuthContext";

export function Navbar() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { isAuthenticated } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const handleNavClick = (href: string, isSection?: boolean) => {
    setMobileOpen(false);
    if (!isSection) {
      navigate(href);
      return;
    }

    const normalizedHash = href.startsWith("#") ? href : `#${href}`;
    if (location.pathname !== "/") {
      navigate(`/${normalizedHash}`);
      return;
    }

    navigate(`/${normalizedHash}`, { replace: true });
    const targetId = normalizedHash.replace(/^#/, "");
    const target = document.getElementById(targetId);
    if (target && typeof target.scrollIntoView === "function") {
      target.scrollIntoView({ behavior: "smooth" });
    }
  };

  return (
    <header className="fixed inset-x-0 top-0 z-40 border-b border-white/[0.06] bg-[#0A0A0A]/80 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-[1320px] items-center justify-between px-4 sm:px-6 lg:px-8">
        <BrandMark to="/" />

        <nav
          className="hidden items-center gap-8 lg:flex"
          aria-label="Primary navigation"
        >
          {PUBLIC_NAV_LINKS.map((item) => (
            <button
              key={item.label}
              type="button"
              onClick={() => handleNavClick(item.href, item.isSection)}
              className="text-xs font-normal tracking-[0.08em] text-[#71717A] transition-colors hover:text-white"
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="hidden items-center gap-3 lg:flex">
          {isAuthenticated ? (
            <Button asChild variant="primary" size="sm">
              <Link to="/dashboard">Open Workspace</Link>
            </Button>
          ) : (
            <>
              <Button asChild variant="ghost" size="sm">
                <Link to="/login">Login</Link>
              </Button>
              <Button asChild variant="primary" size="sm">
                <Link to="/register">Get Started</Link>
              </Button>
            </>
          )}
          <ThemeToggle />
        </div>

        <div className="flex items-center gap-2 lg:hidden">
          <ThemeToggle className="h-10 px-2.5" />
          <button
            type="button"
            className="inline-flex h-10 w-10 items-center justify-center border border-white/10 text-white transition-colors hover:border-white/30"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileOpen}
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="border-t border-white/[0.06] bg-[#0A0A0A] px-6 py-6 lg:hidden">
          <nav className="flex flex-col gap-1" aria-label="Mobile navigation">
            {PUBLIC_NAV_LINKS.map((item) => (
              <button
                key={item.label}
                type="button"
                onClick={() => handleNavClick(item.href, item.isSection)}
                className="border-b border-white/[0.06] py-3 text-left text-sm font-light text-white/90 transition-colors hover:text-[#6366F1]"
              >
                {item.label}
              </button>
            ))}
          </nav>
          <div className="mt-5 flex flex-col gap-3">
            {isAuthenticated ? (
              <Button asChild variant="primary" className="w-full justify-center">
                <Link to="/dashboard" onClick={() => setMobileOpen(false)}>
                  Open Workspace
                </Link>
              </Button>
            ) : (
              <>
                <Button asChild variant="outline" className="w-full justify-center">
                  <Link to="/login" onClick={() => setMobileOpen(false)}>
                    Login
                  </Link>
                </Button>
                <Button asChild variant="primary" className="w-full justify-center">
                  <Link to="/register" onClick={() => setMobileOpen(false)}>
                    Get Started
                  </Link>
                </Button>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
