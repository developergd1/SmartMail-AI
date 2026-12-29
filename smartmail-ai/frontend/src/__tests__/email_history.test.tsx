import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { AppRoutes } from "@/routes/AppRoutes";

const MOCK_USER = {
  id: "user-hist-1",
  full_name: "Aman Sharma",
  email: "aman@example.com",
  account_type: "user" as const,
  workspace_id: "ws-hist-1",
  company_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  last_login_at: "2026-12-24T10:00:00Z",
};

const MOCK_WORKSPACE = {
  id: "ws-hist-1",
  owner_user_id: "user-hist-1",
  workspace_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
};

const GMAIL_ACCOUNT = {
  id: "acc-1",
  workspace_id: "ws-hist-1",
  owner_user_id: "user-hist-1",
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

const SENT_ITEM = {
  email_id: "email-sent-1",
  email_account_id: "acc-1",
  provider: "gmail" as const,
  sender_email: "aman@gmail.com",
  sender_display_name: "Aman Gmail",
  to: ["client@acme.com"],
  cc: ["lead@acme.com"],
  bcc_count: 1,
  subject: "Q4 Proposal Sent",
  body_preview: "Proposal attached.",
  body_type: "html" as const,
  attachment_count: 1,
  attachments: [
    {
      document_id: "doc-1",
      filename: "proposal.pdf",
      mime_type: "application/pdf",
      size: 10240,
      storage_provider: "cloudinary",
    },
  ],
  provider_message_id: "gmail-msg-99",
  status: "sent" as const,
  delivery: {
    status: "accepted" as const,
    last_checked_at: "2026-12-24T12:00:00Z",
    delivered_at: null,
    bounced_at: null,
    failure_reason: null,
  },
  error_code: null,
  error_message: null,
  created_at: "2026-12-24T12:00:00Z",
  updated_at: "2026-12-24T12:00:00Z",
  sent_at: "2026-12-24T12:00:00Z",
};

const DRAFT_ITEM = {
  ...SENT_ITEM,
  email_id: "email-draft-1",
  subject: "Roadmap Draft",
  body_preview: "Draft roadmap notes",
  attachment_count: 0,
  attachments: [],
  provider_message_id: null,
  status: "draft" as const,
  delivery: {
    status: "unknown" as const,
    last_checked_at: null,
    delivered_at: null,
    bounced_at: null,
    failure_reason: null,
  },
  sent_at: null,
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

describe("Phase 8 Email History & Drafts UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders summary counts, filters, inspects detail modal, checks delivery, and opens draft in Compose", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-hist-1",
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
      if (url.includes("/email-history?")) {
        const parsed = new URL(url, "http://localhost");
        const statusParam = parsed.searchParams.get("status");
        const items =
          statusParam === "draft"
            ? [DRAFT_ITEM]
            : [SENT_ITEM, DRAFT_ITEM];
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              items,
              total: items.length,
              page: 1,
              limit: 10,
              total_pages: 1,
              counts: { total: 2, sent: 1, draft: 1, failed: 0, sending: 0 },
            },
          })
        );
      }
      if (url.endsWith("/email-history/email-sent-1")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              ...SENT_ITEM,
              body_content: "<p>Proposal attached.</p>",
              bcc: null,
            },
          })
        );
      }
      if (url.endsWith("/email-history/email-sent-1/check-delivery")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              ...SENT_ITEM,
              body_content: "<p>Proposal attached.</p>",
              bcc: null,
            },
          })
        );
      }
      if (
        url.endsWith("/email-history/email-draft-1") &&
        (!init?.method || init.method === "GET")
      ) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              ...DRAFT_ITEM,
              body_content: "<p>Draft roadmap notes</p>",
              bcc: ["secret@acme.com"],
            },
          })
        );
      }
      if (url.endsWith("/health") || url.endsWith("/health/database")) {
        return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderAt("/history");

    await waitFor(() => {
      expect(screen.getByText("Q4 Proposal Sent")).toBeInTheDocument();
      expect(screen.getByText("Roadmap Draft")).toBeInTheDocument();
    });

    // Open Sent detail modal
    const viewButtons = screen.getAllByRole("button", { name: /View Details/i });
    fireEvent.click(viewButtons[0]);

    await waitFor(() => {
      expect(screen.getByText("EMAIL RECORD DETAIL")).toBeInTheDocument();
      expect(screen.getByText("proposal.pdf")).toBeInTheDocument();
      expect(screen.getByText("1 hidden BCC recipient(s)")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Check Delivery/i }));
    fireEvent.click(screen.getByRole("button", { name: /Close detail view/i }));

    // Filter to drafts and open draft in Compose
    fireEvent.change(screen.getByLabelText("Filter by status"), {
      target: { value: "draft" },
    });

    await waitFor(() => {
      expect(screen.queryByText("Q4 Proposal Sent")).not.toBeInTheDocument();
      expect(screen.getByText("Roadmap Draft")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /View Details/i }));
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Edit Draft in Compose/i })
      ).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Edit Draft in Compose/i })
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { level: 1, name: "Compose Email" })
      ).toBeInTheDocument();
      expect(screen.getByDisplayValue("Roadmap Draft")).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /Update Draft/i })
      ).toBeInTheDocument();
    });
  });

  it("allows saving a new draft from Compose Email", async () => {
    const draftSpy = vi.fn();

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-hist-2",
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
      if (url.endsWith("/email-history/drafts") && init?.method === "POST") {
        draftSpy(JSON.parse(String(init.body)));
        return Promise.resolve(
          makeJsonResponse(
            {
              success: true,
              message: "Email draft saved.",
              data: {
                ...DRAFT_ITEM,
                subject: "New Saved Draft",
                body_content: "Draft body",
                bcc: [],
              },
            },
            201
          )
        );
      }
      if (url.endsWith("/health") || url.endsWith("/health/database")) {
        return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderAt("/compose");

    await waitFor(() => {
      expect(screen.getByLabelText("From Account")).toHaveValue("acc-1");
    });

    fireEvent.change(screen.getByLabelText("Subject"), {
      target: { value: "New Saved Draft" },
    });
    fireEvent.change(screen.getByLabelText("Message"), {
      target: { value: "Draft body" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Save Draft/i }));

    await waitFor(() => {
      expect(screen.getByText("Email draft saved.")).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /Update Draft/i })
      ).toBeInTheDocument();
    });
    expect(draftSpy).toHaveBeenCalledWith(
      expect.objectContaining({ subject: "New Saved Draft", body: "Draft body" })
    );
  });
});
