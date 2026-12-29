import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { AppRoutes } from "@/routes/AppRoutes";

const MOCK_USER = {
  id: "user-docs-1",
  full_name: "Priya Nair",
  email: "priya@example.com",
  account_type: "user" as const,
  workspace_id: "ws-docs-1",
  company_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
  last_login_at: "2026-12-22T10:00:00Z",
};

const MOCK_WORKSPACE = {
  id: "ws-docs-1",
  owner_user_id: "user-docs-1",
  workspace_name: "Growth India",
  status: "active" as const,
  approval_status: "approved" as const,
  created_at: "2026-12-20T10:00:00Z",
};

const DOC_1 = {
  id: "doc-1",
  workspace_id: "ws-docs-1",
  owner_user_id: "user-docs-1",
  original_filename: "proposal-q4.pdf",
  file_extension: "pdf",
  mime_type: "application/pdf",
  file_size: 102400,
  storage_provider: "cloudinary",
  cloudinary_asset_id: "asset-1",
  cloudinary_public_id: "smartmail-documents/workspace_ws-docs-1/doc-1",
  cloudinary_resource_type: "image" as const,
  cloudinary_delivery_type: "authenticated" as const,
  document_status: "available" as const,
  upload_status: "completed" as const,
  is_deleted: false,
  preview_supported: true,
  created_at: "2026-12-22T10:00:00Z",
  updated_at: "2026-12-22T10:00:00Z",
  deleted_at: null,
};

const DOC_2 = {
  id: "doc-2",
  workspace_id: "ws-docs-1",
  owner_user_id: "user-docs-1",
  original_filename: "summary-notes.txt",
  file_extension: "txt",
  mime_type: "text/plain",
  file_size: 2048,
  storage_provider: "cloudinary",
  cloudinary_asset_id: "asset-2",
  cloudinary_public_id: "smartmail-documents/workspace_ws-docs-1/doc-2.txt",
  cloudinary_resource_type: "raw" as const,
  cloudinary_delivery_type: "authenticated" as const,
  document_status: "available" as const,
  upload_status: "completed" as const,
  is_deleted: false,
  preview_supported: true,
  created_at: "2026-12-22T11:00:00Z",
  updated_at: "2026-12-22T11:00:00Z",
  deleted_at: null,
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

describe("Phase 5 Documents & Compose Attachment Selection UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders empty state, filters/searches, previews text document, and deletes with confirmation", async () => {
    let activeDocs = [DOC_1, DOC_2];
    let deletedCalled = false;

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-docs-1",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/documents/config")) {
        return Promise.resolve(
          makeJsonResponse({
            cloudinary_configured: true,
            max_file_size_mb: 25,
            max_files_per_upload: 10,
            url_expiry_seconds: 300,
            allowed_extensions: ["pdf", "txt", "png"],
          })
        );
      }
      if (url.includes("/documents/doc-2/preview")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              document_id: "doc-2",
              original_filename: "summary-notes.txt",
              file_extension: "txt",
              mime_type: "text/plain",
              preview_supported: true,
              preview_kind: "text",
              signed_url: "https://api.cloudinary.com/v1_1/sw5xd9qk/raw/download?sig=1",
              expires_at: 1800000000,
              text_content: "Quarterly document summary text line.",
              message: null,
            },
          })
        );
      }
      if (url.endsWith("/documents/doc-1") && init?.method === "DELETE") {
        deletedCalled = true;
        activeDocs = activeDocs.filter((d) => d.id !== "doc-1");
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Document deleted successfully.",
            data: { ...DOC_1, document_status: "deleted", is_deleted: true },
          })
        );
      }
      if (url.includes("/documents?")) {
        const parsed = new URL(url, "http://localhost");
        const search = parsed.searchParams.get("search")?.toLowerCase() ?? "";
        const filtered = activeDocs.filter((d) =>
          d.original_filename.toLowerCase().includes(search)
        );
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: {
              items: filtered,
              total: filtered.length,
              page: 1,
              limit: 10,
              total_pages: 1,
            },
          })
        );
      }
      if (url.endsWith("/health") || url.endsWith("/health/database")) {
        return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    renderAppAt("/documents");

    await waitFor(() => {
      expect(screen.getByText("proposal-q4.pdf")).toBeInTheDocument();
      expect(screen.getByText("summary-notes.txt")).toBeInTheDocument();
    });

    // Preview text document.
    fireEvent.click(
      screen.getByRole("button", { name: "Preview summary-notes.txt" })
    );
    await waitFor(() => {
      expect(
        screen.getByText("Quarterly document summary text line.")
      ).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "Close preview" }));

    // Delete doc-1 with confirmation dialog.
    fireEvent.click(
      screen.getByRole("button", { name: "Delete proposal-q4.pdf" })
    );
    expect(
      screen.getByRole("dialog", { name: "Confirm document deletion" })
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Confirm Delete/i }));

    await waitFor(() => {
      expect(deletedCalled).toBe(true);
      expect(screen.queryByText("proposal-q4.pdf")).not.toBeInTheDocument();
    });

    // Search for non-existent filename shows filter empty state cleanly.
    fireEvent.change(
      screen.getByLabelText("Search documents by filename"),
      { target: { value: "does-not-exist" } }
    );
    await waitFor(() => {
      expect(
        screen.getByText(/No documents match your current filters/i)
      ).toBeInTheDocument();
    });
  });

  it("handles signed direct upload queue with progress, partial failure, and Compose attachment selection", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "jwt-docs-2",
            token_type: "bearer",
            expires_in: 900,
            user: MOCK_USER,
            workspace: MOCK_WORKSPACE,
          })
        );
      }
      if (url.endsWith("/documents/config")) {
        return Promise.resolve(
          makeJsonResponse({
            cloudinary_configured: true,
            max_file_size_mb: 25,
            max_files_per_upload: 10,
            url_expiry_seconds: 300,
            allowed_extensions: ["pdf", "txt"],
          })
        );
      }
      if (url.endsWith("/documents/upload/initiate")) {
        const body = JSON.parse(String(init?.body || "{}"));
        if (String(body.original_filename).endsWith(".exe")) {
          return Promise.resolve(
            makeJsonResponse({ detail: "Unsupported file format '.exe'." }, 400)
          );
        }
        return Promise.resolve(
          makeJsonResponse(
            {
              success: true,
              document_id: "doc-uploaded-1",
              original_filename: body.original_filename,
              file_extension: "txt",
              mime_type: "text/plain",
              upload_params: {
                upload_url: "https://api.cloudinary.com/v1_1/sw5xd9qk/raw/upload",
                cloud_name: "sw5xd9qk",
                api_key: "396376183427136",
                timestamp: 1700000000,
                signature: "sig",
                public_id: "smartmail-documents/workspace_ws-docs-1/doc-uploaded-1.txt",
                resource_type: "raw",
                delivery_type: "authenticated",
                overwrite: false,
                unique_filename: false,
              },
            },
            201
          )
        );
      }
      if (url.endsWith("/documents/upload/complete")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            message: "Document uploaded and verified successfully.",
            data: DOC_2,
          })
        );
      }
      if (url.includes("/documents?")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            data: { items: [DOC_1, DOC_2], total: 2, page: 1, limit: 10, total_pages: 1 },
          })
        );
      }
      if (url.endsWith("/documents/attachments/validate")) {
        return Promise.resolve(
          makeJsonResponse({
            success: true,
            attachments: [
              {
                document_id: DOC_1.id,
                original_filename: DOC_1.original_filename,
                file_extension: DOC_1.file_extension,
                mime_type: DOC_1.mime_type,
                file_size: DOC_1.file_size,
                document_status: "available",
              },
            ],
          })
        );
      }
      if (url.endsWith("/health") || url.endsWith("/health/database")) {
        return Promise.resolve(makeJsonResponse({ status: "ok", connected: true }));
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });

    // Mock XMLHttpRequest for direct Cloudinary upload.
    class MockXHR {
      status = 200;
      timeout = 0;
      responseText = JSON.stringify({
        asset_id: "asset-2",
        public_id: "smartmail-documents/workspace_ws-docs-1/doc-uploaded-1.txt",
        version: 1700000000,
        signature: "cld_sig",
        resource_type: "raw",
      });
      upload: { onprogress?: (e: ProgressEvent) => void } = {};
      onload?: () => void;
      onerror?: () => void;
      ontimeout?: () => void;
      open() {}
      send() {
        this.upload.onprogress?.({
          lengthComputable: true,
          loaded: 50,
          total: 100,
        } as ProgressEvent);
        this.onload?.();
      }
    }
    vi.stubGlobal("XMLHttpRequest", MockXHR);

    // 1. Test multi-file partial failure + success on /documents.
    const { unmount } = renderAppAt("/documents");
    await waitFor(() => {
      expect(screen.getByTestId("document-file-input")).toBeInTheDocument();
    });

    const okFile = new File(["hello"], "ok.txt", { type: "text/plain" });
    const badFile = new File(["MZ"], "bad.exe", { type: "application/octet-stream" });

    fireEvent.change(screen.getByTestId("document-file-input"), {
      target: { files: [okFile, badFile] },
    });

    await waitFor(() => {
      expect(screen.getByText(/Uploaded: 1/i)).toBeInTheDocument();
      expect(screen.getByText(/Failed: 1/i)).toBeInTheDocument();
      expect(
        screen.getByText("Unsupported file format '.exe'.")
      ).toBeInTheDocument();
    });

    unmount();

    // 2. Test Compose Email attachment selector & removal.
    renderAppAt("/compose");
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Attach Document/i })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Attach Document/i }));

    await waitFor(() => {
      expect(screen.getByText("proposal-q4.pdf")).toBeInTheDocument();
    });

    const checkboxes = screen.getAllByRole("checkbox");
    fireEvent.click(checkboxes[0]);
    fireEvent.click(screen.getByRole("button", { name: /Attach Selected \(1\)/i }));

    await waitFor(() => {
      expect(screen.getByText("Attached Documents (1)")).toBeInTheDocument();
      expect(screen.getByText("proposal-q4.pdf")).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: "Remove proposal-q4.pdf" })
    );
    expect(screen.getByText("Attached Documents (0)")).toBeInTheDocument();
  });
});
