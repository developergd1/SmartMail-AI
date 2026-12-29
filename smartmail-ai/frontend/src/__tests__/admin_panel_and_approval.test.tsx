import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AiAssistantProvider } from "@/contexts/AiAssistantContext";
import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { AppRoutes } from "@/routes/AppRoutes";

const SUPER_ADMIN_USER = {
  id: "admin-1",
  full_name: "Platform Super Admin",
  email: "admin@smartmail.ai",
  account_type: "super_admin" as const,
  workspace_id: "ws-admin-1",
  company_name: "SmartMail AI Platform",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  last_login_at: "2026-12-26T10:00:00Z",
};

const ADMIN_WORKSPACE = {
  id: "ws-admin-1",
  owner_user_id: "admin-1",
  workspace_name: "Platform Administration Workspace",
  status: "active" as const,
  created_at: "2026-12-20T10:00:00Z",
};

const PENDING_USER = {
  id: "user-pending-1",
  full_name: "Riya Verma",
  email: "riya@example.com",
  account_type: "user" as const,
  workspace_id: "ws-riya-1",
  company_name: "Verma Co",
  status: "active" as const,
  approval_status: "pending" as const,
  approval_requested_at: "2026-12-26T10:05:00Z",
  approved_at: null,
  created_at: "2026-12-26T10:05:00Z",
  updated_at: "2026-12-26T10:05:00Z",
  last_login_at: "2026-12-26T10:05:00Z",
};

const USER_WORKSPACE = {
  id: "ws-riya-1",
  owner_user_id: "user-pending-1",
  workspace_name: "Verma Co",
  status: "active" as const,
  created_at: "2026-12-26T10:05:00Z",
};

function makeJsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Admin Panel Isolation & User Approval Workflow", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("renders only admin controls in the admin panel without User Profile or workspace features", async () => {
    const approvalSpy = vi.fn();

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "adm-jwt",
            token_type: "bearer",
            expires_in: 900,
            user: SUPER_ADMIN_USER,
            workspace: ADMIN_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/admin/users")) {
        return Promise.resolve(
          makeJsonResponse([
            {
              ...SUPER_ADMIN_USER,
              updated_at: "2026-12-26T10:00:00Z",
            },
            PENDING_USER,
          ])
        );
      }
      if (
        url.endsWith("/admin/users/user-pending-1/approval") &&
        init?.method === "PATCH"
      ) {
        const body = JSON.parse(String(init.body));
        approvalSpy(body);
        return Promise.resolve(
          makeJsonResponse({
            ...PENDING_USER,
            approval_status: body.approval_status,
            approved_at: "2026-12-26T10:10:00Z",
          })
        );
      }
      return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
    });

    render(
      <MemoryRouter initialEntries={["/admin/users"]}>
        <ThemeProvider>
          <HealthProvider>
            <AuthProvider>
              <AiAssistantProvider>
                <AppRoutes />
              </AiAssistantProvider>
            </AuthProvider>
          </HealthProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(
        screen.getByText("User Approvals & Account Administration")
      ).toBeInTheDocument();
      expect(screen.getByText("riya@example.com")).toBeInTheDocument();
    });

    // Admin panel must NOT show User Profile, Dashboard, Compose Email, Documents, Email History, Settings, or AI Assistant.
    expect(screen.queryByText("User Profile")).not.toBeInTheDocument();
    expect(screen.queryByText("Compose Email")).not.toBeInTheDocument();
    expect(screen.queryByText("Documents")).not.toBeInTheDocument();
    expect(screen.queryByText("Email History")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Open AI Email Assistant" })
    ).not.toBeInTheDocument();

    // Super admin's own profile row should not clutter the user approval queue.
    expect(screen.queryByText("admin@smartmail.ai")).not.toBeInTheDocument();

    // Admin approves the pending user.
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => {
      expect(approvalSpy).toHaveBeenCalledWith({
        approval_status: "approved",
        note: undefined,
      });
      expect(
        screen.getByText(/Approved riya@example\.com/i)
      ).toBeInTheDocument();
    });
  });

  it("redirects /admin to /admin/login when unauthenticated", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(makeJsonResponse({ detail: "No session" }, 401));
      }
      return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
    });

    render(
      <MemoryRouter initialEntries={["/admin"]}>
        <ThemeProvider>
          <HealthProvider>
            <AuthProvider>
              <AiAssistantProvider>
                <AppRoutes />
              </AiAssistantProvider>
            </AuthProvider>
          </HealthProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { level: 1, name: /Platform Super Admin/i })
      ).toBeInTheDocument();
    });
  });

  it("redirects super admin away from /profile back to /admin/users", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "adm-jwt",
            token_type: "bearer",
            expires_in: 900,
            user: SUPER_ADMIN_USER,
            workspace: ADMIN_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/admin/users")) {
        return Promise.resolve(makeJsonResponse([PENDING_USER]));
      }
      return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
    });

    render(
      <MemoryRouter initialEntries={["/profile"]}>
        <ThemeProvider>
          <HealthProvider>
            <AuthProvider>
              <AiAssistantProvider>
                <AppRoutes />
              </AiAssistantProvider>
            </AuthProvider>
          </HealthProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(
        screen.getByText("User Approvals & Account Administration")
      ).toBeInTheDocument();
    });
    expect(screen.queryByText("My Profile")).not.toBeInTheDocument();
  });

  it("blocks unapproved user from /dashboard and unlocks access after admin approval", async () => {
    let approved = false;

    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "user-jwt",
            token_type: "bearer",
            expires_in: 900,
            user: {
              ...PENDING_USER,
              approval_status: approved ? "approved" : "pending",
            },
            workspace: USER_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: null,
            token_type: "bearer",
            expires_in: null,
            user: {
              ...PENDING_USER,
              approval_status: approved ? "approved" : "pending",
            },
            workspace: USER_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/dashboard/overview")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              workspace_id: "ws-riya-1",
              statistics: {
                total_emails_sent: { value: 0, available: true },
                total_emails_received: { value: null, available: false },
                total_drafts: { value: 0, available: true },
                connected_accounts: { value: 0, available: true },
                stored_documents: { value: 0, available: true },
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
      return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
    });

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <ThemeProvider>
          <HealthProvider>
            <AuthProvider>
              <AiAssistantProvider>
                <AppRoutes />
              </AiAssistantProvider>
            </AuthProvider>
          </HealthProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    // Unapproved user is redirected to Waiting for Admin Approval screen.
    await waitFor(() => {
      expect(
        screen.getByText("Waiting for Admin Approval")
      ).toBeInTheDocument();
    });
    expect(screen.getByText("riya@example.com")).toBeInTheDocument();

    // Admin approves -> user clicks Check Approval Status -> enters Dashboard.
    approved = true;
    fireEvent.click(
      screen.getByRole("button", { name: /Check Approval Status/i })
    );

    await waitFor(() => {
      expect(
        screen.queryByText("Waiting for Admin Approval")
      ).not.toBeInTheDocument();
      expect(screen.getByText("Riya Verma")).toBeInTheDocument();
    });
  });

  it("allows admin to inspect per-user activity and view the User Activity Monitor", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "adm-jwt",
            token_type: "bearer",
            expires_in: 900,
            user: SUPER_ADMIN_USER,
            workspace: ADMIN_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/admin/users")) {
        return Promise.resolve(makeJsonResponse([PENDING_USER]));
      }
      if (url.endsWith(`/admin/users/${PENDING_USER.id}`)) {
        return Promise.resolve(makeJsonResponse(PENDING_USER));
      }
      if (url.includes(`/admin/users/${PENDING_USER.id}/activity`)) {
        return Promise.resolve(
          makeJsonResponse({
            user: PENDING_USER,
            stats: {
              emails_sent_count: 4,
              drafts_count: 1,
              documents_count: 2,
              connected_accounts_count: 1,
              ai_conversations_count: 3,
              total_activities: 2,
            },
            items: [
              {
                id: "act-1",
                user_id: PENDING_USER.id,
                user_full_name: PENDING_USER.full_name,
                user_email: PENDING_USER.email,
                workspace_id: PENDING_USER.workspace_id,
                activity_type: "email_sent",
                description: "Sent email to client@example.com",
                created_at: "2026-12-26T12:00:00Z",
              },
            ],
            total: 1,
            limit: 25,
            offset: 0,
          })
        );
      }
      if (url.includes("/admin/activity")) {
        return Promise.resolve(
          makeJsonResponse({
            items: [
              {
                id: "act-1",
                user_id: PENDING_USER.id,
                user_full_name: PENDING_USER.full_name,
                user_email: PENDING_USER.email,
                workspace_id: PENDING_USER.workspace_id,
                activity_type: "user_logged_in",
                description: "Signed in to account.",
                created_at: "2026-12-26T12:05:00Z",
              },
            ],
            total: 1,
            limit: 100,
            offset: 0,
          })
        );
      }
      return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
    });

    render(
      <MemoryRouter initialEntries={["/admin/users"]}>
        <ThemeProvider>
          <HealthProvider>
            <AuthProvider>
              <AiAssistantProvider>
                <AppRoutes />
              </AiAssistantProvider>
            </AuthProvider>
          </HealthProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("riya@example.com")).toBeInTheDocument();
    });

    // Clicking directly on the user's email / row opens ONLY that user's activity
    fireEvent.click(screen.getByText("riya@example.com"));
    await waitFor(() => {
      expect(
        screen.getByText("User-Specific Activity & Audit (Only Selected User)")
      ).toBeInTheDocument();
      expect(
        screen.getByText("Sent email to client@example.com")
      ).toBeInTheDocument();
      expect(screen.getByText("Emails Sent")).toBeInTheDocument();
    });

    // Navigate to User Activity page from sidebar link
    fireEvent.click(screen.getByRole("link", { name: "User Activity" }));
    await waitFor(() => {
      expect(
        screen.getByText("User Activity & Audit Feed")
      ).toBeInTheDocument();
      expect(screen.getByText("Signed in to account.")).toBeInTheDocument();
    });
  });
});
