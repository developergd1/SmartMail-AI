import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { AppRoutes } from "@/routes/AppRoutes";

function LocationDisplay() {
  const location = useLocation();
  return (
    <div data-testid="location-display">
      {`${location.pathname}${location.search}${location.hash}`}
    </div>
  );
}

function makeJsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Website URL Fixing & Canonical Routing", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(makeJsonResponse({ detail: "Missing" }, 401));
      }
      if (url.endsWith("/health")) {
        return Promise.resolve(makeJsonResponse({ status: "ok" }));
      }
      if (url.endsWith("/health/database")) {
        return Promise.resolve(
          makeJsonResponse({ status: "ok", connected: true })
        );
      }
      return Promise.resolve(makeJsonResponse({}, 404));
    });
  });

  it("normalizes trailing slashes on routes while preserving query and hash", async () => {
    render(
      <MemoryRouter initialEntries={["/login/?next=1#top"]}>
        <HealthProvider>
          <AuthProvider>
            <AppRoutes />
            <LocationDisplay />
          </AuthProvider>
        </HealthProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("location-display")).toHaveTextContent(
        "/login?next=1#top"
      );
    });
    expect(screen.getByText("Sign In to SmartMail AI")).toBeInTheDocument();
  });

  it("updates URL hash when clicking section links in Navbar and HeroSection", async () => {
    const scrollIntoViewMock = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoViewMock;

    render(
      <MemoryRouter initialEntries={["/"]}>
        <HealthProvider>
          <AuthProvider>
            <AppRoutes />
            <LocationDisplay />
          </AuthProvider>
        </HealthProvider>
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole("button", { name: "Features" }));
    await waitFor(() => {
      expect(screen.getByTestId("location-display")).toHaveTextContent(
        "/#features"
      );
    });
    expect(scrollIntoViewMock).toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "How It Works" }));
    await waitFor(() => {
      expect(screen.getByTestId("location-display")).toHaveTextContent(
        "/#how-it-works"
      );
    });
  });

  it("preserves full path and query parameters when redirecting from ProtectedRoute through LoginPage", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(makeJsonResponse({ detail: "Missing" }, 401));
      }
      if (url.endsWith("/auth/login")) {
        return Promise.resolve(
          makeJsonResponse({
            access_token: "tok",
            user: {
              id: "u1",
              full_name: "Test User",
              email: "user@example.com",
              account_type: "workspace_user",
              workspace_id: "w1",
              status: "active",
              approval_status: "approved",
            },
            workspace: { id: "w1", name: "Acme", slug: "acme" },
          })
        );
      }
      if (url.endsWith("/email-accounts")) {
        return Promise.resolve(makeJsonResponse({ data: [] }));
      }
      return Promise.resolve(makeJsonResponse({ status: "ok" }));
    });

    render(
      <MemoryRouter initialEntries={["/settings?provider=gmail#accounts"]}>
        <HealthProvider>
          <AuthProvider>
            <AppRoutes />
            <LocationDisplay />
          </AuthProvider>
        </HealthProvider>
      </MemoryRouter>
    );

    const emailInput = await screen.findByLabelText("Email");
    const passwordInput = screen.getByLabelText("Password");

    fireEvent.change(emailInput, { target: { value: "user@example.com" } });
    fireEvent.change(passwordInput, { target: { value: "SmartMail#2026" } });
    fireEvent.click(screen.getByRole("button", { name: /Sign In/i }));

    await waitFor(() => {
      expect(screen.getByTestId("location-display")).toHaveTextContent(
        "/settings?provider=gmail#accounts"
      );
    });
  });
});
