import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { AppRoutes } from "@/routes/AppRoutes";

const MOCK_USER = {
  id: "user-p9-1",
  full_name: "Aman Sharma",
  email: "aman@example.com",
  account_type: "user" as const,
  workspace_id: "ws-p9-1",
  company_name: "Growth India",
  phone_number: "+91 9876543210",
  timezone: "Asia/Kolkata",
  preferences: {
    email_notifications: true,
    send_confirmation_required: true,
    default_body_type: "html" as const,
  },
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  updated_at: "2026-12-24T10:00:00Z",
  last_login_at: "2026-12-24T10:00:00Z",
};

const MOCK_WORKSPACE = {
  id: "ws-p9-1",
  owner_user_id: "user-p9-1",
  workspace_name: "Growth India",
  company_name: "Growth India",
  industry: "SaaS",
  website: "https://growthindia.example.com",
  business_phone: "+91 9876500000",
  business_address: "Bengaluru, India",
  country: "India",
  timezone: "Asia/Kolkata",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  updated_at: "2026-12-24T10:00:00Z",
};

const SMTP_ACCOUNT = {
  id: "acc-smtp-1",
  workspace_id: "ws-p9-1",
  owner_user_id: "user-p9-1",
  provider: "smtp" as const,
  email_address: "sender@growthindia.com",
  display_name: "Growth Mail",
  account_status: "connected" as const,
  is_default: false,
  scopes: [],
  smtp_host: "smtp.growthindia.com",
  smtp_port: 587,
  smtp_encryption: "starttls" as const,
  smtp_username: "sender@growthindia.com",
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

function renderSettings() {
  return render(
    <MemoryRouter initialEntries={["/settings"]}>
      <HealthProvider>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </HealthProvider>
    </MemoryRouter>
  );
}

describe("Phase 9 Complete Settings UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("supports setting default account, updating profile, workspace, preferences, and security tab", async () => {
    const profilePatchSpy = vi.fn();
    const workspacePatchSpy = vi.fn();

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-p9-1",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(
          makeJsonResponse({ success: true, data: [SMTP_ACCOUNT] })
        );
      }
      if (url.endsWith("/email-accounts/acc-smtp-1/set-default")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Default sending account updated.",
            data: { ...SMTP_ACCOUNT, is_default: true },
          })
        );
      }
      if (url.endsWith("/users/me") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(makeJsonResponse(MOCK_USER));
      }
      if (url.endsWith("/users/me") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body));
        profilePatchSpy(body);
        return Promise.resolve(makeJsonResponse({ ...MOCK_USER, ...body }));
      }
      if (url.endsWith("/workspace") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(makeJsonResponse(MOCK_WORKSPACE));
      }
      if (url.endsWith("/workspace") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body));
        workspacePatchSpy(body);
        return Promise.resolve(makeJsonResponse({ ...MOCK_WORKSPACE, ...body }));
      }
      if (url.endsWith("/health") || url.endsWith("/health/database")) {
        return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderSettings();

    // 1. Default account action on Connected Accounts tab
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Set Default" })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "Set Default" }));
    await waitFor(() => {
      expect(screen.getByText("Default sending account updated.")).toBeInTheDocument();
      expect(screen.getByText("Default")).toBeInTheDocument();
    });

    // 2. Profile Settings tab
    fireEvent.click(screen.getByRole("button", { name: "Profile Settings" }));
    await waitFor(() => {
      expect(screen.getByLabelText("Full Name")).toHaveValue("Aman Sharma");
    });
    fireEvent.change(screen.getByLabelText("Full Name"), {
      target: { value: "Aman K. Sharma" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Profile" }));
    await waitFor(() => {
      expect(screen.getByText("Profile settings updated.")).toBeInTheDocument();
    });
    expect(profilePatchSpy).toHaveBeenCalledWith(
      expect.objectContaining({ full_name: "Aman K. Sharma" })
    );

    // 3. Workspace Profile tab
    fireEvent.click(screen.getByRole("button", { name: "Workspace Profile" }));
    await waitFor(() => {
      expect(screen.getByLabelText("Workspace Name")).toHaveValue("Growth India");
    });
    fireEvent.change(screen.getByLabelText("Website (Optional)"), {
      target: { value: "https://smartmail.example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Workspace Profile" }));
    await waitFor(() => {
      expect(screen.getByText("Workspace profile updated.")).toBeInTheDocument();
    });
    expect(workspacePatchSpy).toHaveBeenCalledWith(
      expect.objectContaining({ website: "https://smartmail.example.com" })
    );

    // 4. Account Security tab shows Password Change + Delete Account
    fireEvent.click(screen.getByRole("button", { name: "Account Security" }));
    expect(screen.getByText("Password & Session Security")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete My Account" })).toBeInTheDocument();

    // 5. Preferences tab
    fireEvent.click(screen.getByRole("button", { name: "Preferences" }));
    await waitFor(() => {
      expect(screen.getByText("Account Preferences")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Preferences" }));
    await waitFor(() => {
      expect(screen.getByText("Account preferences saved.")).toBeInTheDocument();
    });
  });
});
