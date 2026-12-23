import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WORKFLOW_STAGE_CONTENT } from "@/constants/landingAnimations";
import { AuthProvider } from "@/contexts/AuthContext";
import { HealthProvider } from "@/contexts/HealthContext";
import { LandingPage } from "@/pages/landing/LandingPage";
import { FeaturesSection } from "@/pages/landing/sections/FeaturesSection";
import { WorkflowSpectrumSection } from "@/pages/landing/sections/WorkflowSpectrumSection";

type ObserverCallback = IntersectionObserverCallback;

let observerCallbacks: ObserverCallback[] = [];
let mockReducedMotion = false;

function triggerIntersection(isIntersecting: boolean) {
  for (const cb of observerCallbacks) {
    cb(
      [{ isIntersecting } as IntersectionObserverEntry],
      {} as IntersectionObserver
    );
  }
}

describe("Homepage Feature-Driven Animations", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    observerCallbacks = [];
    mockReducedMotion = false;

    window.IntersectionObserver = class {
      constructor(cb: ObserverCallback) {
        observerCallbacks.push(cb);
      }
      observe() {}
      unobserve() {}
      disconnect() {}
      takeRecords() {
        return [];
      }
      readonly root = null;
      readonly rootMargin = "";
      readonly thresholds = [];
    } as unknown as typeof IntersectionObserver;

    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches:
        query === "(prefers-reduced-motion: reduce)" ? mockReducedMotion : false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("renders all four Core Workspace Module UI animations with accurate product details", () => {
    render(<FeaturesSection />);

    expect(screen.getByText("Core Workspace Modules")).toBeInTheDocument();
    expect(screen.getByText("AI Email Assistant")).toBeInTheDocument();
    expect(screen.getByText("Smart Email Composition")).toBeInTheDocument();
    expect(screen.getByText("Document Management")).toBeInTheDocument();
    expect(screen.getByText("Email Activity Tracking")).toBeInTheDocument();

    // Feature 01: Prompt -> AI Processing -> Draft
    expect(
      screen.getByText("Write a professional follow-up email...")
    ).toBeInTheDocument();

    // Feature 02: Recipient, Subject, Attachment, never shown as sent
    expect(screen.getByText("john@example.com")).toBeInTheDocument();
    expect(screen.getByText("Project Update")).toBeInTheDocument();
    expect(screen.getAllByText("project-report.pdf").length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByText(/opened/i)).not.toBeInTheDocument();

    // Feature 03: Document Management metadata & states
    expect(screen.getByText("2.4 MB")).toBeInTheDocument();
    expect(screen.getByText("Validating file...")).toBeInTheDocument();
    expect(screen.getByText("Securely stored")).toBeInTheDocument();

    // Feature 04: Activity Tracking timeline (Drafted, Sent, Delivered only)
    expect(screen.getByText("Email drafted")).toBeInTheDocument();
    expect(screen.getByText("Email sent")).toBeInTheDocument();
    expect(screen.getByText("Delivered")).toBeInTheDocument();
  });

  it("cycles Core Workspace Module animations when visible and pauses when offscreen", () => {
    render(<FeaturesSection />);

    act(() => {
      triggerIntersection(true);
    });

    // Advance AI Email Assistant through Prompt -> Generating response...
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.getByText("Generating response...")).toBeInTheDocument();

    // Move offscreen and confirm timers pause cleanly
    act(() => {
      triggerIntersection(false);
    });
    act(() => {
      vi.advanceTimersByTime(5000);
    });
    expect(screen.getByText("Generating response...")).toBeInTheDocument();
  });

  it("supports automatic progression, manual stage selection, keyboard navigation, and idle resume in Intelligent Email Workflow", () => {
    render(<WorkflowSpectrumSection />);

    expect(
      screen.getByText("From Prompt to Dispatched Thread")
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "See how SmartMail AI brings drafting, refinement, document attachments and multi-recipient delivery together in one workflow."
      )
    ).toBeInTheDocument();

    act(() => {
      triggerIntersection(true);
    });

    const tab1 = screen.getByRole("tab", { name: /STAGE 01/i });
    const tab2 = screen.getByRole("tab", { name: /STAGE 02/i });
    const tab3 = screen.getByRole("tab", { name: /STAGE 03/i });
    const tab4 = screen.getByRole("tab", { name: /STAGE 04/i });

    expect(tab1).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText(/Write a professional project update email\./)).toBeInTheDocument();

    // Auto-progression advances to Stage 2
    act(() => {
      vi.advanceTimersByTime(WORKFLOW_STAGE_CONTENT.stageDurationMs);
    });
    expect(tab2).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("REFINING EMAIL")).toBeInTheDocument();
    expect(screen.getByText("Professional")).toBeInTheDocument();

    // Manual selection switches to Stage 3 and pauses auto-play
    fireEvent.click(tab3);
    expect(tab3).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("proposal.xlsx")).toBeInTheDocument();
    expect(screen.getByText("presentation.pptx")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Resume automatic workflow progression/i })
    ).toBeInTheDocument();

    // Should stay on Stage 3 during pause window before idle resume
    act(() => {
      vi.advanceTimersByTime(WORKFLOW_STAGE_CONTENT.stageDurationMs);
    });
    expect(tab3).toHaveAttribute("aria-selected", "true");

    // Keyboard ArrowRight switches to Stage 4
    fireEvent.keyDown(tab3, { key: "ArrowRight" });
    expect(tab4).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("sarah@example.com")).toBeInTheDocument();
    expect(screen.getByText("team@example.com")).toBeInTheDocument();
    expect(screen.queryByText(/Email delivered/i)).not.toBeInTheDocument();

    // Idle timer resumes auto-progression and cycles back to Stage 1
    act(() => {
      vi.advanceTimersByTime(WORKFLOW_STAGE_CONTENT.manualResumeIdleMs);
    });
    act(() => {
      vi.advanceTimersByTime(WORKFLOW_STAGE_CONTENT.stageDurationMs);
    });
    expect(tab1).toHaveAttribute("aria-selected", "true");
  });

  it("renders stable completed states and preserves manual stage selection under prefers-reduced-motion", () => {
    mockReducedMotion = true;

    render(
      <>
        <FeaturesSection />
        <WorkflowSpectrumSection />
      </>
    );

    // Core modules immediately display final stable content
    expect(screen.getByText("Draft ready")).toBeInTheDocument();
    expect(screen.getByText("Ready for review")).toBeInTheDocument();

    // Workflow renders completed Stage 1 without auto-advancing
    const tab1 = screen.getByRole("tab", { name: /STAGE 01/i });
    const tab4 = screen.getByRole("tab", { name: /STAGE 04/i });
    expect(tab1).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("READY FOR REFINEMENT")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(10000);
    });
    expect(tab1).toHaveAttribute("aria-selected", "true");

    // Manual selection still works and shows Stage 4 completed ready state
    fireEvent.click(tab4);
    expect(tab4).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("READY TO DISPATCH")).toBeInTheDocument();
  });

  it("renders full LandingPage without console errors and keeps existing sections and CTAs intact", async () => {
    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return Promise.resolve(
          new Response(JSON.stringify({ detail: "Missing" }), {
            status: 401,
            headers: { "Content-Type": "application/json" },
          })
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify({ status: "ok" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      );
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <HealthProvider>
          <AuthProvider>
            <LandingPage />
          </AuthProvider>
        </HealthProvider>
      </MemoryRouter>
    );

    expect(screen.getByText("Core Workspace Modules")).toBeInTheDocument();
    expect(screen.getByText("From Prompt to Dispatched Thread")).toBeInTheDocument();
    expect(screen.getByText("Built for Multi-Tenant Teams")).toBeInTheDocument();
    expect(screen.getByText("Platform Fundamentals")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Get Started/i }).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("button", { name: /Explore Features/i })).toBeInTheDocument();
    expect(consoleErrorSpy).not.toHaveBeenCalled();
  });
});
