import { Link } from "react-router-dom";

import { BrandMark } from "@/components/common/BrandMark";
import { ConnectionStatusBar } from "@/components/common/ConnectionStatusBar";
import { useAuth } from "@/contexts/AuthContext";

export function Footer() {
  const { isAuthenticated } = useAuth();

  return (
    <footer className="border-t border-white/10 bg-[#0A0A0A]">
      <div className="mx-auto max-w-[1320px] px-4 py-12 sm:px-6 sm:py-16 lg:px-8">
        <div className="grid grid-cols-1 gap-10 border-b border-white/[0.06] pb-12 sm:grid-cols-2 sm:gap-12 lg:grid-cols-4">
          <div className="space-y-4">
            <BrandMark to="/" size="md" showSublabel />
            <p className="max-w-xs text-sm font-normal leading-relaxed text-[#D4D4D8]">
              AI-powered email workspace for structured outreach, intelligent
              drafting, and unified document sharing.
            </p>
          </div>

          <div>
            <p className="font-mono-light text-xs font-medium uppercase tracking-[0.14em] text-[#A1A1AA]">
              Product
            </p>
            <ul className="mt-4 space-y-2.5 text-sm font-normal">
              <li>
                <Link
                  to="/#product"
                  className="text-white/80 transition-colors hover:text-white"
                >
                  Overview
                </Link>
              </li>
              <li>
                <Link
                  to="/#how-it-works"
                  className="text-white/80 transition-colors hover:text-white"
                >
                  Intelligent Workflow
                </Link>
              </li>
              <li>
                <Link
                  to="/#about"
                  className="text-white/80 transition-colors hover:text-white"
                >
                  About &amp; FAQ
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <p className="font-mono-light text-xs font-medium uppercase tracking-[0.14em] text-[#A1A1AA]">
              Features
            </p>
            <ul className="mt-4 space-y-2.5 text-sm font-normal">
              <li>
                <Link
                  to="/#features"
                  className="text-white/80 transition-colors hover:text-white"
                >
                  AI Email Assistant
                </Link>
              </li>
              <li>
                <Link
                  to="/#features"
                  className="text-white/80 transition-colors hover:text-white"
                >
                  Smart Composition
                </Link>
              </li>
              <li>
                <Link
                  to="/#features"
                  className="text-white/80 transition-colors hover:text-white"
                >
                  Document Management
                </Link>
              </li>
              <li>
                <Link
                  to="/#features"
                  className="text-white/80 transition-colors hover:text-white"
                >
                  Activity Tracking
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <p className="font-mono-light text-xs font-medium uppercase tracking-[0.14em] text-[#A1A1AA]">
              Workspace
            </p>
            <ul className="mt-4 space-y-2.5 text-sm font-normal">
              {isAuthenticated ? (
                <li>
                  <Link
                    to="/dashboard"
                    className="text-white/80 transition-colors hover:text-white"
                  >
                    Open Workspace
                  </Link>
                </li>
              ) : (
                <>
                  <li>
                    <Link
                      to="/login"
                      className="text-white/80 transition-colors hover:text-white"
                    >
                      Login
                    </Link>
                  </li>
                  <li>
                    <Link
                      to="/register"
                      className="text-white/80 transition-colors hover:text-white"
                    >
                      Create Account
                    </Link>
                  </li>
                </>
              )}
            </ul>
          </div>
        </div>

        <div className="mt-8">
          <ConnectionStatusBar compact />
        </div>

        <div className="mt-8 flex flex-col items-start justify-between gap-4 border-t border-white/10 pt-8 text-sm font-normal text-[#A1A1AA] sm:flex-row sm:items-center">
          <p>&copy; {new Date().getFullYear()} Growth India — SmartMail AI. All rights reserved.</p>
          <p className="flex items-center gap-2 font-mono-light text-xs uppercase tracking-[0.12em]">
            <span>Built by</span>
            <span className="font-medium text-[#0898A8]">Growth</span>
            <span className="font-medium text-[#E8A818]">India</span>
          </p>
        </div>
      </div>
    </footer>
  );
}
