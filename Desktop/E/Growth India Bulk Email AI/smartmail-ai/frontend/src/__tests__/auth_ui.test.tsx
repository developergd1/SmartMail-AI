import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { AppRoutes } from "@/routes/AppRoutes";

function makeJsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Auth UI — Password Visibility & Live Security Note", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(makeJsonResponse({ detail: "Missing" }, 401));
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
  });

  it("shows live password security rules and toggles password visibility on /register", async () => {
    render(
      <MemoryRouter initialEntries={["/register"]}>
        <HealthProvider>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </HealthProvider>
      </MemoryRouter>
    );

    const passwordInput = await screen.findByLabelText("Password");
    const confirmInput = screen.getByLabelText("Confirm Password");

    expect(passwordInput).toHaveAttribute("type", "password");

    // Focusing/typing reveals the Password Security Note with clear rule guidance.
    fireEvent.focus(passwordInput);
    expect(screen.getByText("Password Security Note")).toBeInTheDocument();
    expect(screen.getByText("One uppercase letter (A-Z)")).toBeInTheDocument();
    expect(screen.getByText("One lowercase letter (a-z)")).toBeInTheDocument();
    expect(screen.getByText("One number (0-9)")).toBeInTheDocument();
    expect(screen.getByText(/One special character/i)).toBeInTheDocument();

    fireEvent.change(passwordInput, { target: { value: "weak" } });
    expect(screen.getByText("Weak")).toBeInTheDocument();

    fireEvent.change(passwordInput, { target: { value: "SmartMail#2026" } });
    await waitFor(() => {
      expect(screen.getByText("Strong")).toBeInTheDocument();
    });

    fireEvent.change(confirmInput, { target: { value: "SmartMail#2026" } });
    expect(screen.getByText("Passwords match")).toBeInTheDocument();

    // Toggle visibility button switches input type between password and text.
    const toggleButtons = screen.getAllByRole("button", { name: "Show password" });
    fireEvent.click(toggleButtons[0]);
    expect(passwordInput).toHaveAttribute("type", "text");

    const hideButton = screen.getByRole("button", { name: "Hide password" });
    fireEvent.click(hideButton);
    expect(passwordInput).toHaveAttribute("type", "password");
  });
});
