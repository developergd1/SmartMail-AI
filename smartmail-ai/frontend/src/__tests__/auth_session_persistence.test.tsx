import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { AppRoutes } from "@/routes/AppRoutes";

const MOCK_USER = {
  id: "user-1",
  full_name: "Aman Sharma",
  email: "aman@example.com",
  account_type: "user" as const,
  workspace_id: "ws-1",
  company_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  last_login_at: "2026-12-23T10:00:00Z",
};

const MOCK_WORKSPACE = {
  id: "ws-1",
  owner_user_id: "user-1",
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

describe("Auth Session Persistence & Refresh Resilience", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  afterEach(() => {
    window.localStorage.clear();
  });

  it("retries transient 503 during bootstrap /auth/refresh and keeps the user logged in", async () => {
    window.localStorage.setItem("smartmail_session_hint", "1");
    let refreshCalls = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        refreshCalls += 1;
        if (refreshCalls === 1) {
          return Promise.resolve(
            makeJsonResponse({ detail: "Database service is temporarily unavailable." }, 503)
          );
        }
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-recovered",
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
            data: {
              statistics: {
                total_emails_sent: { value: null, available: false },
                total_emails_received: { value: null, available: false },
                total_drafts: { value: null, available: false },
                connected_accounts: { value: 0, available: true },
                stored_documents: { value: 0, available: true },
              },
            },
          })
        );
      }
      if (url.endsWith("/dashboard/connected-accounts")) {
        return Promise.resolve(makeJsonResponse({ data: [] }));
      }
      if (url.includes("/dashboard/recent-activity")) {
        return Promise.resolve(
          makeJsonResponse({ data: { items: [], total: 0 } })
        );
      }
      return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
    });

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <HealthProvider>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </HealthProvider>
      </MemoryRouter>
    );

    await waitFor(
      () => {
        expect(screen.getAllByText(/Aman Sharma/i).length).toBeGreaterThanOrEqual(1);
      },
      { timeout: 4000 }
    );
    expect(refreshCalls).toBe(2);
    expect(window.localStorage.getItem("smartmail_session_hint")).toBe("1");
  });

  it("does not clear active user session when 401 token refresh encounters a transient 503", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/login")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-initial",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({ detail: "Temporary DB outage" }, 503)
        );
      }
      if (url.endsWith("/dashboard/overview")) {
        return Promise.resolve(makeJsonResponse({ detail: "Expired" }, 401));
      }
      if (url.endsWith("/dashboard/connected-accounts")) {
        return Promise.resolve(makeJsonResponse({ data: [] }));
      }
      if (url.includes("/dashboard/recent-activity")) {
        return Promise.resolve(
          makeJsonResponse({ data: { items: [], total: 0 } })
        );
      }
      return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
    });

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <HealthProvider>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </HealthProvider>
      </MemoryRouter>
    );

    fireEvent.change(await screen.findByLabelText("Email"), {
      target: { value: "aman@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "SmartMail#2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign In/i }));

    // Even when dashboard/overview returns 401 and refresh hits 503, user remains in Dashboard (not kicked to /login).
    await waitFor(
      () => {
        expect(screen.getAllByText(/Aman Sharma/i).length).toBeGreaterThanOrEqual(1);
      },
      { timeout: 4000 }
    );
    expect(screen.queryByText("Sign In to SmartMail AI")).not.toBeInTheDocument();
    expect(window.localStorage.getItem("smartmail_session_hint")).toBe("1");
  });
});
