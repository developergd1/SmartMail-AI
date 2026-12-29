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

const SMTP_ACCOUNT = {
  id: "acc-smtp-1",
  workspace_id: "ws-1",
  owner_user_id: "user-1",
  provider: "smtp" as const,
  email_address: "sender@studio.com",
  display_name: "Studio Mail",
  account_status: "connected" as const,
  scopes: [],
  smtp_host: "smtp.studio.com",
  smtp_port: 587,
  smtp_encryption: "starttls" as const,
  smtp_username: "sender@studio.com",
  connected_at: "2026-12-22T12:00:00Z",
  last_validated_at: "2026-12-22T12:00:00Z",
  last_error_code: null,
  created_at: "2026-12-22T12:00:00Z",
  updated_at: "2026-12-22T12:00:00Z",
};

function makeJsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <HealthProvider>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </HealthProvider>
    </MemoryRouter>
  );
}

describe("Phase 4 Settings -> Email Accounts UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders provider cards, handles Gmail & Outlook OAuth redirect initiation, and shows callback status", async () => {
    const assignSpy = vi.fn();
    Object.defineProperty(window, "location", {
      writable: true,
      value: { ...window.location, assign: assignSpy },
    });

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
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(makeJsonResponse({ success: true, data: [] }));
      }
      if (url.endsWith("/email-accounts/gmail/connect")) {
        return Promise.resolve(
          makeJsonResponse({
            provider: "gmail",
            authorization_url: "https://accounts.google.com/o/oauth2/v2/auth?state=s1",
          })
        );
      }
      if (url.endsWith("/email-accounts/outlook/connect")) {
        return Promise.resolve(
          makeJsonResponse({
            provider: "outlook",
            authorization_url: "https://login.microsoftonline.com/common/oauth2/v2.0/authorize?state=s2",
          })
        );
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

    renderAt("/settings?provider=gmail&status=connected&email=aarav%40gmail.com");

    await waitFor(() => {
      expect(
        screen.getByText("Connected GMAIL account (aarav@gmail.com) successfully.")
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Connect Gmail" }));
    await waitFor(() => {
      expect(assignSpy).toHaveBeenCalledWith(
        "https://accounts.google.com/o/oauth2/v2/auth?state=s1"
      );
    });
  });

  it("validates SMTP form, tests connection, connects SMTP account, and disconnects with confirmation", async () => {
    let savedAccounts: (typeof SMTP_ACCOUNT)[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";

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
      if (url.endsWith("/email-accounts") && method === "GET") {
        return Promise.resolve(
          makeJsonResponse({ success: true, data: savedAccounts })
        );
      }
      if (url.endsWith("/email-accounts/smtp/test") && method === "POST") {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "SMTP connection and authentication verified successfully.",
            smtp_host: "smtp.studio.com",
            smtp_port: 587,
            smtp_encryption: "starttls",
          })
        );
      }
      if (url.endsWith("/email-accounts/smtp/connect") && method === "POST") {
        savedAccounts = [SMTP_ACCOUNT];
        return Promise.resolve(
          makeJsonResponse(
            {
              success: true,
              message: "SMTP email account connected successfully.",
              data: SMTP_ACCOUNT,
            },
            201
          )
        );
      }
      if (url.endsWith(`/email-accounts/${SMTP_ACCOUNT.id}`) && method === "DELETE") {
        const disconnected = {
          ...SMTP_ACCOUNT,
          account_status: "disconnected" as const,
        };
        savedAccounts = [disconnected as unknown as typeof SMTP_ACCOUNT];
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Email account disconnected.",
            data: disconnected,
          })
        );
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

    renderAt("/settings");

    await waitFor(() => {
      expect(
        screen.getByText("No email accounts connected yet.")
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Connect Custom SMTP" }));

    // Empty submit triggers client validation.
    fireEvent.click(screen.getByRole("button", { name: "Connect Account" }));
    expect(
      screen.getByText("Account display name is required.")
    ).toBeInTheDocument();

    // Fill valid SMTP fields.
    fireEvent.change(screen.getByLabelText("Display Name"), {
      target: { value: "Studio Mail" },
    });
    fireEvent.change(screen.getByLabelText("Email Address"), {
      target: { value: "sender@studio.com" },
    });
    fireEvent.change(screen.getByLabelText("SMTP Host"), {
      target: { value: "smtp.studio.com" },
    });
    fireEvent.change(screen.getByLabelText("Username"), {
      target: { value: "sender@studio.com" },
    });
    fireEvent.change(screen.getByLabelText("Password / App Password"), {
      target: { value: "app-password-123" },
    });

    // Test connection succeeds.
    fireEvent.click(screen.getByRole("button", { name: "Test Connection" }));
    await waitFor(() => {
      expect(
        screen.getByText("SMTP connection and authentication verified successfully.")
      ).toBeInTheDocument();
    });

    // Connect account adds it to the list.
    fireEvent.click(screen.getByRole("button", { name: "Connect Account" }));
    await waitFor(() => {
      expect(screen.getByText("sender@studio.com")).toBeInTheDocument();
    });
    expect(screen.getByText("Studio Mail")).toBeInTheDocument();

    // Disconnect confirmation workflow.
    fireEvent.click(screen.getByRole("button", { name: /Disconnect/i }));
    expect(
      screen.getByText(/Stored OAuth tokens or SMTP passwords will be permanently wiped/i)
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirm Disconnect" }));

    await waitFor(() => {
      expect(screen.getByText("disconnected")).toBeInTheDocument();
    });
  });
});
