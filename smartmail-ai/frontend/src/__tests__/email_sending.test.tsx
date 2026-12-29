import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { AppRoutes } from "@/routes/AppRoutes";

const MOCK_USER = {
  id: "user-send-1",
  full_name: "Aman Sharma",
  email: "aman@example.com",
  account_type: "user" as const,
  workspace_id: "ws-send-1",
  company_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  last_login_at: "2026-12-24T10:00:00Z",
};

const MOCK_WORKSPACE = {
  id: "ws-send-1",
  owner_user_id: "user-send-1",
  workspace_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
};

const GMAIL_ACCOUNT = {
  id: "acc-gmail-1",
  workspace_id: "ws-send-1",
  owner_user_id: "user-send-1",
  provider: "gmail" as const,
  email_address: "aman@gmail.com",
  display_name: "Aman Gmail",
  account_status: "connected" as const,
  scopes: ["https://www.googleapis.com/auth/gmail.send"],
  connected_at: "2026-12-24T10:00:00Z",
  last_validated_at: "2026-12-24T10:00:00Z",
  last_error_code: null,
  created_at: "2026-12-24T10:00:00Z",
  updated_at: "2026-12-24T10:00:00Z",
};

function makeJsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderCompose(initialEntry: string | { pathname: string; state?: unknown } = "/compose") {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <HealthProvider>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </HealthProvider>
    </MemoryRouter>
  );
}

describe("Phase 7 Compose & Email Sending UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("loads connected account, confirms sending, displays status, and handles AI draft without auto-sending", async () => {
    const sendSpy = vi.fn();

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-send-1",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(
          makeJsonResponse({ success: true, data: [GMAIL_ACCOUNT] })
        );
      }
      if (url.endsWith("/emails/send") && init?.method === "POST") {
        const parsed = JSON.parse(String(init.body));
        sendSpy(parsed);
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Email sent successfully.",
            data: {
              email_id: "email-rec-1",
              provider_message_id: "gmail-msg-1",
              email_account_id: "acc-gmail-1",
              provider: "gmail",
              status: "sent",
              recipient_count: 3,
              sent_at: "2026-12-24T17:00:00Z",
            },
          })
        );
      }
      if (url.endsWith("/emails/sending-status/email-rec-1")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              email_id: "email-rec-1",
              email_account_id: "acc-gmail-1",
              provider: "gmail",
              to: ["client@example.com"],
              cc: ["lead@example.com"],
              bcc_count: 1,
              subject: "AI Generated Subject",
              body_preview: "AI body text",
              attachment_ids: [],
              provider_message_id: "gmail-msg-1",
              status: "sent",
              error_code: null,
              error_message: null,
              created_at: "2026-12-24T17:00:00Z",
              sent_at: "2026-12-24T17:00:00Z",
            },
          })
        );
      }
      if (url.endsWith("/health") || url.endsWith("/health/database")) {
        return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderCompose({
      pathname: "/compose",
      state: {
        aiDraft: {
          subject: "AI Generated Subject",
          body: "<p>AI body text</p>",
          body_type: "html",
        },
      },
    });

    await waitFor(() => {
      expect(
        screen.getByDisplayValue("AI Generated Subject")
      ).toBeInTheDocument();
      expect(screen.getByLabelText("From Account")).toHaveValue("acc-gmail-1");
    });

    // AI draft must never auto-send without user action
    expect(sendSpy).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("To"), {
      target: { value: "client@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "+ CC" }));
    fireEvent.change(screen.getByLabelText("CC"), {
      target: { value: "lead@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "+ BCC" }));
    fireEvent.change(screen.getByLabelText("BCC"), {
      target: { value: "audit@example.com" },
    });

    fireEvent.click(screen.getByRole("button", { name: /Send Email/i }));

    await waitFor(() => {
      expect(screen.getByText("Confirm Sending Email")).toBeInTheDocument();
      expect(screen.getByText("aman@gmail.com (GMAIL)")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Confirm & Send/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Email accepted by GMAIL for delivery/i)
      ).toBeInTheDocument();
      expect(screen.getByText("email-rec-1")).toBeInTheDocument();
    });

    expect(sendSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        email_account_id: "acc-gmail-1",
        to: ["client@example.com"],
        cc: ["lead@example.com"],
        bcc: ["audit@example.com"],
        subject: "AI Generated Subject",
        body: "<p>AI body text</p>",
        body_type: "html",
      })
    );

    fireEvent.click(screen.getByRole("button", { name: /Check Status/i }));
    await waitFor(() => {
      expect(screen.getByText("SENT")).toBeInTheDocument();
    });
  });

  it("displays backend sending errors clearly", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-send-2",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(
          makeJsonResponse({ success: true, data: [GMAIL_ACCOUNT] })
        );
      }
      if (url.endsWith("/emails/send") && init?.method === "POST") {
        return Promise.resolve(
          makeJsonResponse(
            {
              success: false,
              message: "The connected email account requires reauthorization.",
              error: { code: "EMAIL_ACCOUNT_REAUTH_REQUIRED" },
            },
            401
          )
        );
      }
      if (url.endsWith("/health") || url.endsWith("/health/database")) {
        return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderCompose("/compose");

    await waitFor(() => {
      expect(screen.getByLabelText("From Account")).toHaveValue("acc-gmail-1");
    });

    fireEvent.change(screen.getByLabelText("To"), {
      target: { value: "client@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Subject"), {
      target: { value: "Test Error" },
    });
    fireEvent.change(screen.getByLabelText("Message"), {
      target: { value: "Hello" },
    });

    fireEvent.click(screen.getByRole("button", { name: /Send Email/i }));
    await waitFor(() => {
      expect(screen.getByText("Confirm Sending Email")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Confirm & Send/i }));

    await waitFor(() => {
      expect(
        screen.getByText("The connected email account requires reauthorization.")
      ).toBeInTheDocument();
    });
  });

  it("allows scheduling a 1-to-1 message for a future date/time and cancelling the schedule", async () => {
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-sched-1",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(
          makeJsonResponse({ success: true, data: [GMAIL_ACCOUNT] })
        );
      }
      if (url.endsWith("/emails/send") && init?.method === "POST") {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Email scheduled successfully.",
            data: {
              email_id: "email-sched-99",
              provider_message_id: null,
              email_account_id: "acc-gmail-1",
              provider: "gmail",
              status: "queued",
              recipient_count: 1,
              scheduled_at: "2030-01-15T10:30:00Z",
              sent_at: null,
            },
          })
        );
      }
      if (url.endsWith("/emails/cancel-scheduled/email-sched-99")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              email_id: "email-sched-99",
              email_account_id: "acc-gmail-1",
              provider: "gmail",
              to: ["client@example.com"],
              cc: [],
              bcc_count: 0,
              subject: "Scheduled Hello",
              body_preview: "Hello",
              attachment_ids: [],
              provider_message_id: null,
              status: "failed",
              error_code: "SCHEDULE_CANCELLED",
              error_message: "Scheduled send was cancelled before dispatch.",
              created_at: "2026-12-25T10:00:00Z",
              scheduled_at: "2030-01-15T10:30:00Z",
              sent_at: null,
            },
          })
        );
      }
      if (url.endsWith("/health") || url.endsWith("/health/database")) {
        return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderCompose("/compose");

    await waitFor(() => {
      expect(screen.getByLabelText("From Account")).toHaveValue("acc-gmail-1");
    });

    fireEvent.change(screen.getByLabelText("To"), {
      target: { value: "client@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Subject"), {
      target: { value: "Scheduled Hello" },
    });
    fireEvent.change(screen.getByLabelText("Message"), {
      target: { value: "Hello" },
    });
    fireEvent.change(screen.getByLabelText(/Schedule Send Time/i), {
      target: { value: "2030-01-15T10:30" },
    });

    fireEvent.click(screen.getByRole("button", { name: /Schedule Email/i }));
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Confirm & Schedule/i })
      ).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Confirm & Schedule/i })
    );

    await waitFor(() => {
      expect(screen.getByText(/Email scheduled for/i)).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /Cancel Schedule/i })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Cancel Schedule/i }));
    await waitFor(() => {
      expect(screen.getByText("FAILED")).toBeInTheDocument();
    });
  });

  it("dispatches >50 recipients via /emails/send-bulk and shows bulk completion status", async () => {
    const bulkSendSpy = vi.fn();
    const extracted = Array.from({ length: 120 }, (_, i) => ({
      email: `lead${i}@example.com`,
      name: `Lead ${i}`,
      company: "Acme",
      row_number: i + 2,
      sheet_name: "Sheet1",
    }));

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-bulk-1",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(
          makeJsonResponse({ success: true, data: [GMAIL_ACCOUNT] })
        );
      }
      if (url.endsWith("/ai-assistant/recipients/extract") && init?.method === "POST") {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Extracted 120 recipients.",
            data: {
              filename: "leads.csv",
              file_format: "csv",
              total_rows: 120,
              valid_count: 120,
              duplicate_count: 0,
              invalid_count: 0,
              recipients: extracted,
              invalid_samples: [],
            },
          })
        );
      }
      if (url.endsWith("/emails/send-bulk") && init?.method === "POST") {
        bulkSendSpy(JSON.parse(String(init.body)));
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Bulk email sent.",
            data: {
              job_id: "bulk-job-1",
              email_account_id: "acc-gmail-1",
              provider: "gmail",
              subject: "Bulk Offer",
              status: "completed",
              total_recipients: 120,
              recipients_sent: 120,
              recipients_failed: 0,
              total_batches: 12,
              batches_completed: 12,
              batch_size: 10,
              last_error: null,
              created_at: "2026-12-25T16:00:00Z",
              completed_at: "2026-12-25T16:00:02Z",
            },
          })
        );
      }
      if (url.endsWith("/health") || url.endsWith("/health/database")) {
        return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderCompose("/compose");

    await waitFor(() => {
      expect(screen.getByLabelText("From Account")).toHaveValue("acc-gmail-1");
    });

    const csvFile = new File(["Email\nlead0@example.com"], "leads.csv", {
      type: "text/csv",
    });
    const fileInput = screen.getByLabelText(
      /Upload CSV or Excel recipient sheet/i
    );
    fireEvent.change(fileInput, { target: { files: [csvFile] } });

    await waitFor(() => {
      expect(screen.getByText(/120 valid/i)).toBeInTheDocument();
      expect(screen.getByText(/Show 200 more/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Subject"), {
      target: { value: "Bulk Offer" },
    });
    fireEvent.change(screen.getByLabelText("Message"), {
      target: { value: "<p>Hello</p>" },
    });

    fireEvent.click(screen.getByRole("button", { name: /Send Email/i }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Confirm & Send/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Confirm & Send/i }));

    await waitFor(() => {
      expect(bulkSendSpy).toHaveBeenCalledTimes(1);
      expect(bulkSendSpy.mock.calls[0][0].to).toHaveLength(120);
      expect(
        screen.getByText(/Bulk email sent to 120 recipients via GMAIL/i)
      ).toBeInTheDocument();
    });
  });
});
