import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AiAssistantProvider } from "@/contexts/AiAssistantContext";
import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { AppRoutes } from "@/routes/AppRoutes";

const MOCK_USER = {
  id: "user-ai-1",
  full_name: "Aman Sharma",
  email: "aman@example.com",
  account_type: "user" as const,
  workspace_id: "ws-ai-1",
  company_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  last_login_at: "2026-12-25T10:00:00Z",
};

const MOCK_WORKSPACE = {
  id: "ws-ai-1",
  owner_user_id: "user-ai-1",
  workspace_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
};

const GMAIL_ACCOUNT = {
  id: "acc-gmail-1",
  workspace_id: "ws-ai-1",
  owner_user_id: "user-ai-1",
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

function renderAt(path = "/compose") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ThemeProvider>
        <AiAssistantProvider>
          <HealthProvider>
            <AuthProvider>
              <AppRoutes />
            </AuthProvider>
          </HealthProvider>
        </AiAssistantProvider>
      </ThemeProvider>
    </MemoryRouter>
  );
}

describe("Compose Email + Circular AI Assistant Drawer + Direct Document Upload", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("removes AI Assistant from sidebar, opens circular AI drawer to generate & send directly, and supports direct document upload in Compose", async () => {
    const sendSpy = vi.fn();

    class MockXHR {
      status = 200;
      timeout = 0;
      responseText = JSON.stringify({
        asset_id: "asset-compose-1",
        public_id: "smartmail-documents/workspace_ws-ai-1/doc-compose-1.pdf",
        version: 1700000000,
        signature: "cld_sig",
        resource_type: "image",
      });
      upload: { onprogress?: (e: ProgressEvent) => void } = {};
      onload?: () => void;
      onerror?: () => void;
      ontimeout?: () => void;
      open() {}
      send() {
        this.upload.onprogress?.({
          lengthComputable: true,
          loaded: 100,
          total: 100,
        } as ProgressEvent);
        this.onload?.();
      }
    }
    vi.stubGlobal("XMLHttpRequest", MockXHR);

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-ai-1",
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
      if (url.endsWith("/documents/upload/initiate") && init?.method === "POST") {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            document_id: "doc-compose-1",
            original_filename: "brochure.pdf",
            file_extension: "pdf",
            mime_type: "application/pdf",
            upload_params: {
              upload_url: "https://api.cloudinary.com/v1_1/demo/image/upload",
              cloud_name: "demo",
              api_key: "key",
              timestamp: 1700000000,
              signature: "sig",
              public_id: "smartmail-documents/workspace_ws-ai-1/doc-compose-1",
              resource_type: "image",
              delivery_type: "authenticated",
              overwrite: false,
              unique_filename: false,
            },
          })
        );
      }
      if (url.endsWith("/documents/upload/complete") && init?.method === "POST") {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Document uploaded.",
            data: {
              id: "doc-compose-1",
              workspace_id: "ws-ai-1",
              owner_user_id: "user-ai-1",
              original_filename: "brochure.pdf",
              file_extension: "pdf",
              mime_type: "application/pdf",
              file_size: 20480,
              storage_provider: "cloudinary",
              cloudinary_asset_id: "asset-compose-1",
              cloudinary_public_id: "smartmail-documents/workspace_ws-ai-1/doc-compose-1",
              cloudinary_resource_type: "image",
              cloudinary_delivery_type: "authenticated",
              document_status: "available",
              upload_status: "completed",
              is_deleted: false,
              preview_supported: true,
              created_at: "2026-12-25T18:30:00Z",
              updated_at: "2026-12-25T18:30:00Z",
              deleted_at: null,
            },
          })
        );
      }
      if (
        url.endsWith("/ai-assistant/generate/stream") &&
        init?.method === "POST"
      ) {
        const encoder = new TextEncoder();
        const sseChunks = [
          'event: delta\ndata: {"subject":"Partnership Proposal","body":"<p>Hello Team,</p>"}\n\n',
          'event: done\ndata: {"success":true,"message":"Email draft generated successfully.","data":{"subject":"Partnership Proposal Follow-Up","body":"<p>Hello Team,</p><p>Thank you for reviewing our proposal.</p>","body_type":"html","tone":"professional","language":"English","model":"gemma-4-31b-it","conversation_id":"conv-1","message_id":"msg-1"}}\n\n',
        ];
        const stream = new ReadableStream({
          start(controller) {
            for (const chunk of sseChunks) {
              controller.enqueue(encoder.encode(chunk));
            }
            controller.close();
          },
        });
        return Promise.resolve(
          new Response(stream, {
            status: 200,
            headers: { "Content-Type": "text/event-stream" },
          })
        );
      }
      if (url.endsWith("/ai-assistant/generate") && init?.method === "POST") {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Email draft generated successfully.",
            data: {
              subject: "Partnership Proposal Follow-Up",
              body: "<p>Hello Team,</p><p>Thank you for reviewing our proposal.</p>",
              body_type: "html",
              tone: "professional",
              language: "English",
              model: "gemma-4-31b-it",
              conversation_id: "conv-1",
              message_id: "msg-1",
            },
          })
        );
      }
      if (
        url.endsWith("/ai-assistant/recipients/extract") &&
        init?.method === "POST"
      ) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Extracted 2 unique valid recipient(s) from leads.csv.",
            data: {
              filename: "leads.csv",
              file_format: "csv",
              total_rows: 2,
              valid_count: 2,
              duplicate_count: 0,
              invalid_count: 0,
              recipients: [
                {
                  email: "lead1@acme.com",
                  name: "Lead One",
                  company: "Acme",
                  row_number: 1,
                  sheet_name: "Sheet1",
                },
                {
                  email: "lead2@beta.io",
                  name: "Lead Two",
                  company: "Beta",
                  row_number: 2,
                  sheet_name: "Sheet1",
                },
              ],
              invalid_samples: [],
            },
          })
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
              email_id: "email-ai-1",
              provider_message_id: "gmail-ai-1",
              email_account_id: "acc-gmail-1",
              provider: "gmail",
              status: "sent",
              recipient_count: parsed.to.length,
              sent_at: "2026-12-25T18:15:00Z",
            },
          })
        );
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderAt("/compose");

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { level: 1, name: "Compose Email" })
      ).toBeInTheDocument();
    });

    // AI Assistant, Bulk Campaigns, and RAG Automation links are removed from sidebar navigation
    const sidebarNav = screen.getByRole("navigation", {
      name: "Workspace navigation",
    });
    expect(sidebarNav).not.toHaveTextContent("AI Assistant");
    expect(sidebarNav).not.toHaveTextContent("Bulk Campaigns");
    expect(sidebarNav).not.toHaveTextContent("RAG Automation");

    // Verify To input uses @gmail.com placeholder
    expect(screen.getByLabelText("To")).toHaveAttribute(
      "placeholder",
      "@gmail.com"
    );

    // Upload CSV/Excel sheet directly next to To in Compose Email
    const composeSheetInput = screen.getByLabelText(
      "Upload CSV or Excel recipient sheet"
    );
    const composeCsv = new File(["email\nlead1@acme.com\nlead2@beta.io\n"], "leads.csv", {
      type: "text/csv",
    });
    fireEvent.change(composeSheetInput, { target: { files: [composeCsv] } });

    await waitFor(() => {
      expect(screen.getByText("lead1@acme.com")).toBeInTheDocument();
      expect(screen.getByText("lead2@beta.io")).toBeInTheDocument();
    });
    // Clear the sheet preview before testing AI drawer upload separately
    fireEvent.click(screen.getByRole("button", { name: "Clear uploaded file" }));

    // Direct upload document inside Compose Email (saved to Documents & attached)
    const directUploadInput = screen.getByLabelText("Upload document directly");
    const pdfFile = new File(["%PDF-1.4"], "brochure.pdf", {
      type: "application/pdf",
    });
    fireEvent.change(directUploadInput, { target: { files: [pdfFile] } });

    await waitFor(() => {
      expect(screen.getByText("brochure.pdf")).toBeInTheDocument();
      expect(
        screen.getByText(/saved to Documents & attached/i)
      ).toBeInTheDocument();
    });

    // Open circular AI Email Assistant button on the side
    const circleBtn = screen.getByRole("button", {
      name: "Open AI Email Assistant",
    });
    expect(circleBtn).toHaveStyle({ borderRadius: "9999px" });
    fireEvent.click(circleBtn);

    const dialog = await screen.findByRole("dialog", {
      name: "AI Email Assistant",
    });
    expect(dialog).toBeInTheDocument();

    // Generate HTML email inside drawer
    fireEvent.change(
      screen.getByLabelText(/What email should the assistant write/i),
      { target: { value: "Write a partnership follow-up HTML email" } }
    );
    fireEvent.click(screen.getByRole("button", { name: /Generate Email/i }));

    await waitFor(() => {
      expect(
        screen.getByDisplayValue("Partnership Proposal Follow-Up")
      ).toBeInTheDocument();
    });

    // Click Send button inside drawer -> auto-fills subject & generated HTML message
    fireEvent.click(screen.getByRole("button", { name: /^Send$/i }));

    await waitFor(() => {
      expect(
        screen.getByLabelText(/Subject \(Auto-filled from AI Output\)/i)
      ).toHaveValue("Partnership Proposal Follow-Up");
    });

    // Dialog should use full-width layout instead of a narrow side drawer
    expect(dialog.className).toContain("inset-0");
    expect(dialog.className).not.toContain("justify-end");

    // Upload document directly inside AI Assistant's Send panel
    const drawerUploadInput = within(dialog).getByLabelText(
      "Upload document directly"
    );
    fireEvent.change(drawerUploadInput, { target: { files: [pdfFile] } });

    await waitFor(() => {
      expect(within(dialog).getByText("brochure.pdf")).toBeInTheDocument();
    });

    // Enter manual email & upload CSV to pick recipient
    fireEvent.change(
      screen.getByLabelText(/To \(type one or more emails/i),
      { target: { value: "manual@gmail.com" } }
    );
    const csvInput = screen.getByLabelText("Upload CSV or Excel recipients");
    const csvFile = new File(["email\nlead1@acme.com\nlead2@beta.io\n"], "leads.csv", {
      type: "text/csv",
    });
    fireEvent.change(csvInput, { target: { files: [csvFile] } });

    await waitFor(() => {
      expect(screen.getByText("lead1@acme.com")).toBeInTheDocument();
    });

    // Uncheck second CSV email so only manual@gmail.com + lead1@acme.com are sent
    const checkboxes = screen.getAllByRole("checkbox");
    fireEvent.click(checkboxes[1]);

    fireEvent.click(
      screen.getByRole("button", { name: /Confirm & Send Email/i })
    );

    await waitFor(() => {
      expect(sendSpy).toHaveBeenCalledTimes(1);
    });

    expect(sendSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        email_account_id: "acc-gmail-1",
        subject: "Partnership Proposal Follow-Up",
        body: "<p>Hello Team,</p><p>Thank you for reviewing our proposal.</p>",
        body_type: "html",
        to: ["manual@gmail.com", "lead1@acme.com"],
        attachments: ["doc-compose-1"],
      })
    );

    await waitFor(() => {
      expect(screen.getByText("email-ai-1")).toBeInTheDocument();
    });

    // Also test transferring AI draft into Compose Email ("Use in Compose")
    fireEvent.click(screen.getByRole("button", { name: /Use in Compose/i }));

    await waitFor(() => {
      expect(
        screen.queryByRole("dialog", { name: "AI Email Assistant" })
      ).not.toBeInTheDocument();
      expect(screen.getByLabelText("Subject")).toHaveValue(
        "Partnership Proposal Follow-Up"
      );
      expect(screen.getByLabelText("Message")).toHaveValue(
        "<p>Hello Team,</p><p>Thank you for reviewing our proposal.</p>"
      );
    });
  }, 15000);
});
