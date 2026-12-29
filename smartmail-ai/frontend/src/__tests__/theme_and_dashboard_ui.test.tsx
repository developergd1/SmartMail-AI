import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { AppRoutes } from "@/routes/AppRoutes";

const MOCK_USER = {
  id: "user-ui-1",
  full_name: "Aman Sharma",
  email: "aman@example.com",
  account_type: "user" as const,
  workspace_id: "ws-ui-1",
  company_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  last_login_at: "2026-12-25T10:00:00Z",
};

const MOCK_WORKSPACE = {
  id: "ws-ui-1",
  owner_user_id: "user-ui-1",
  workspace_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
};

function makeJsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Theme Toggle & Scrollable Recent Activity UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    document.documentElement.classList.remove("theme-light", "theme-dark");
  });

  it("renders Recent Activity inside a scrollable container and toggles Light/Dark theme from top-right header", async () => {
    const items = Array.from({ length: 12 }, (_, idx) => ({
      id: `act-${idx + 1}`,
      activity_type: "email_sent",
      description: `Activity item ${idx + 1}`,
      created_at: "2026-12-25T10:00:00Z",
    }));

    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-ui-1",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/dashboard/overview")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              workspace_id: "ws-ui-1",
              statistics: {
                total_emails_sent: { value: null, available: false },
                total_emails_received: { value: null, available: false },
                total_drafts: { value: null, available: false },
                connected_accounts: { value: 1, available: true },
                stored_documents: { value: 1, available: true },
              },
            },
          })
        );
      }
      if (url.endsWith("/dashboard/connected-accounts")) {
        return Promise.resolve(makeJsonResponse({ success: true, data: [] }));
      }
      if (url.includes("/dashboard/recent-activity")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: { items, total: 12, limit: 12, offset: 0 },
          })
        );
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <ThemeProvider>
          <HealthProvider>
            <AuthProvider>
              <AppRoutes />
            </AuthProvider>
          </HealthProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("recent-activity-scroll")).toBeInTheDocument();
    });

    const scrollContainer = screen.getByTestId("recent-activity-scroll");
    expect(scrollContainer.className).toContain("overflow-y-auto");
    expect(scrollContainer.className).toContain("max-h-[340px]");

    // Toggle from dark to light via top-right theme toggle button
    const lightBtn = screen.getByRole("button", { name: /Switch to light theme/i });
    fireEvent.click(lightBtn);

    expect(document.documentElement.classList.contains("theme-light")).toBe(true);
    expect(window.localStorage.getItem("smartmail_theme_mode")).toBe("light");

    // Toggle back to dark
    const darkBtn = screen.getByRole("button", { name: /Switch to dark theme/i });
    fireEvent.click(darkBtn);

    expect(document.documentElement.classList.contains("theme-dark")).toBe(true);
    expect(window.localStorage.getItem("smartmail_theme_mode")).toBe("dark");
  });
});
