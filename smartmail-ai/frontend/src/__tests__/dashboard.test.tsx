import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { AppRoutes } from "@/routes/AppRoutes";

const MOCK_USER = {
  id: "user-1",
  full_name: "Aarav Verma",
  email: "aarav@example.com",
  account_type: "user" as const,
  workspace_id: "ws-1",
  company_name: "Verma Studio",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  last_login_at: "2026-12-22T10:00:00Z",
};

const MOCK_WORKSPACE = {
  id: "ws-1",
  owner_user_id: "user-1",
  workspace_name: "Verma Studio",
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

function renderAppAt(initialPath: string) {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <HealthProvider>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </HealthProvider>
    </MemoryRouter>
  );
}

describe("Phase 3 Dashboard & Protected Routes", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated users from /dashboard to /login", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({ detail: "Refresh session missing." }, 401)
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(makeJsonResponse({ success: true, data: [] }));
      }
      if (url.endsWith("/health")) {
        return Promise.resolve(
          makeJsonResponse({ status: "ok", message: "SmartMail AI backend is running" })
        );
      }
      if (url.endsWith("/health/database")) {
        return Promise.resolve(
          makeJsonResponse({
            status: "ok",
            database: "smartmail_ai",
            connected: true,
            message: "MongoDB connection is healthy",
          })
        );
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderAppAt("/dashboard");

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /Sign In to SmartMail AI/i })
      ).toBeInTheDocument();
    });
  });

  it("loads authenticated user welcome, unavailable/zero stats, empty accounts, and empty activity", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-token-1",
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
              workspace_id: "ws-1",
              statistics: {
                total_emails_sent: { value: null, available: false },
                total_emails_received: { value: null, available: false },
                total_drafts: { value: null, available: false },
                connected_accounts: { value: 0, available: true },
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
            data: { items: [], total: 0, limit: 10, offset: 0 },
          })
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(makeJsonResponse({ success: true, data: [] }));
      }
      if (url.endsWith("/health")) {
        return Promise.resolve(
          makeJsonResponse({ status: "ok", message: "SmartMail AI backend is running" })
        );
      }
      if (url.endsWith("/health/database")) {
        return Promise.resolve(
          makeJsonResponse({
            status: "ok",
            database: "smartmail_ai",
            connected: true,
            message: "MongoDB connection is healthy",
          })
        );
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderAppAt("/dashboard");

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Welcome back, Aarav Verma" })
      ).toBeInTheDocument();
    });

    expect(
      screen.getByText("Here's an overview of your email workspace.")
    ).toBeInTheDocument();

    // Unavailable metrics show "Not available yet"; confirmed zero connected accounts shows "0".
    await waitFor(() => {
      expect(screen.getAllByText("Not available yet")).toHaveLength(3);
    });
    expect(screen.getByText("0")).toBeInTheDocument();

    // Empty states for connected accounts and recent activity.
    await waitFor(() => {
      expect(
        screen.getByText("No email accounts connected yet.")
      ).toBeInTheDocument();
      expect(screen.getByText("No workspace activity yet.")).toBeInTheDocument();
    });
  });

  it("renders populated connected accounts, recent activity, Quick Compose navigation, and logout", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-token-1",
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
              workspace_id: "ws-1",
              statistics: {
                total_emails_sent: { value: null, available: false },
                total_emails_received: { value: null, available: false },
                total_drafts: { value: null, available: false },
                connected_accounts: { value: 1, available: true },
              },
            },
          })
        );
      }
      if (url.endsWith("/dashboard/connected-accounts")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: [
              {
                id: "acc-1",
                provider: "gmail",
                email_address: "aarav@gmail.com",
                display_name: "Aarav Personal",
                connection_status: "connected",
              },
            ],
          })
        );
      }
      if (url.includes("/dashboard/recent-activity")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              items: [
                {
                  id: "act-1",
                  activity_type: "email_account_connected",
                  description: "Connected aarav@gmail.com",
                  created_at: "2026-12-22T12:00:00Z",
                },
              ],
              total: 1,
              limit: 10,
              offset: 0,
            },
          })
        );
      }
      if (url.endsWith("/auth/logout")) {
        return Promise.resolve(
          makeJsonResponse({ message: "Logged out successfully." })
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(makeJsonResponse({ success: true, data: [] }));
      }
      if (url.endsWith("/health")) {
        return Promise.resolve(
          makeJsonResponse({ status: "ok", message: "SmartMail AI backend is running" })
        );
      }
      if (url.endsWith("/health/database")) {
        return Promise.resolve(
          makeJsonResponse({
            status: "ok",
            database: "smartmail_ai",
            connected: true,
            message: "MongoDB connection is healthy",
          })
        );
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderAppAt("/dashboard");

    await waitFor(() => {
      expect(screen.getByText("aarav@gmail.com")).toBeInTheDocument();
    });
    expect(screen.getByText("Connected aarav@gmail.com")).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();

    // Quick Compose navigates to /compose placeholder page.
    fireEvent.click(screen.getByRole("link", { name: /Quick Compose/i }));
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { level: 1, name: "Compose Email" })
      ).toBeInTheDocument();
    });

    // Logout calls /auth/logout and redirects to /login.
    const logoutButtons = screen.getAllByRole("button", { name: /Logout/i });
    fireEvent.click(logoutButtons[0]);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /Sign In to SmartMail AI/i })
      ).toBeInTheDocument();
    });
    expect(
      fetchMock.mock.calls.some(([callUrl]) => String(callUrl).endsWith("/auth/logout"))
    ).toBe(true);
  });

  it("displays explicit error states when dashboard APIs fail instead of showing zero", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-token-1",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.includes("/dashboard/")) {
        return Promise.resolve(
          makeJsonResponse(
            { detail: "Database service is temporarily unavailable." },
            503
          )
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(makeJsonResponse({ success: true, data: [] }));
      }
      if (url.endsWith("/health")) {
        return Promise.resolve(
          makeJsonResponse({ status: "ok", message: "SmartMail AI backend is running" })
        );
      }
      if (url.endsWith("/health/database")) {
        return Promise.resolve(
          makeJsonResponse({
            status: "error",
            database: "smartmail_ai",
            connected: false,
            message: "MongoDB is currently unreachable",
          }, 503)
        );
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderAppAt("/dashboard");

    await waitFor(() => {
      expect(
        screen.getAllByText("Database service is temporarily unavailable.")
      ).toHaveLength(3);
    });
    expect(screen.getAllByRole("button", { name: /Retry/i })).toHaveLength(3);
  });

  it("supports loading skeletons, sidebar navigation, mobile drawer, and Connect Email Account flow", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-token-1",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/dashboard/overview")) {
        return new Promise((resolve) =>
          setTimeout(
            () =>
              resolve(
                makeJsonResponse({
                  success: true,
                  data: {
                    workspace_id: "ws-1",
                    statistics: {
                      total_emails_sent: { value: null, available: false },
                      total_emails_received: { value: null, available: false },
                      total_drafts: { value: null, available: false },
                      connected_accounts: { value: 0, available: true },
                    },
                  },
                })
              ),
            30
          )
        );
      }
      if (url.endsWith("/dashboard/connected-accounts")) {
        return Promise.resolve(makeJsonResponse({ success: true, data: [] }));
      }
      if (url.includes("/dashboard/recent-activity")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: { items: [], total: 0, limit: 10, offset: 0 },
          })
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(makeJsonResponse({ success: true, data: [] }));
      }
      if (url.endsWith("/health")) {
        return Promise.resolve(
          makeJsonResponse({ status: "ok", message: "SmartMail AI backend is running" })
        );
      }
      if (url.endsWith("/health/database")) {
        return Promise.resolve(
          makeJsonResponse({
            status: "ok",
            database: "smartmail_ai",
            connected: true,
            message: "MongoDB connection is healthy",
          })
        );
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderAppAt("/dashboard");

    await waitFor(() => {
      expect(screen.getAllByTestId("stat-skeleton")).toHaveLength(4);
    });

    await waitFor(() => {
      expect(screen.getByText("0")).toBeInTheDocument();
    });

    // Open mobile navigation drawer and close it.
    fireEvent.click(screen.getByRole("button", { name: /Open navigation drawer/i }));
    expect(screen.getByRole("navigation", { name: /Mobile workspace navigation/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Close navigation drawer/i }));

    // Click "Connect Email Account" -> navigates to Settings Email Accounts page.
    const connectLinks = screen.getAllByRole("link", { name: /Connect Email Account/i });
    fireEvent.click(connectLinks[0]);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { level: 1, name: "Email Accounts" })
      ).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Connect Gmail" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Connect Outlook" })).toBeInTheDocument();
  });
});
