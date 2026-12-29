import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";

import { RevealBlock } from "@/components/animations/RevealBlock";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";

export function ClosingCtaSection() {
  const { isAuthenticated } = useAuth();
  const [showContactInfo, setShowContactInfo] = useState(false);

  return (
    <section className="bg-[#0F0F11] py-24 sm:py-28">
      <div className="mx-auto max-w-[1320px] px-6 sm:px-8">
        <RevealBlock>
          <div className="border border-white/10 bg-[#0A0A0A] p-8 sm:p-14">
            <p className="font-mono-light text-[11px] uppercase tracking-[0.24em] text-[#6366F1]">
              SMARTMAIL AI WORKSPACE
            </p>
            <h2 className="mt-4 max-w-2xl text-3xl font-light tracking-[-0.02em] text-white sm:text-5xl">
              Make Every Email Smarter.
            </h2>
            <p className="mt-4 max-w-xl text-base font-light text-[#71717A]">
              Bring AI-assisted communication and document sharing into one
              intelligent workspace.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Button asChild variant="primary" size="lg">
                <Link to={isAuthenticated ? "/dashboard" : "/register"}>
                  Get Started
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button
                type="button"
                variant="outline"
                size="lg"
                onClick={() => setShowContactInfo((prev) => !prev)}
                aria-expanded={showContactInfo}
              >
                Contact Us
              </Button>
            </div>

            {showContactInfo && (
              <div className="mt-8 border-t border-white/10 pt-6 text-sm font-light text-[#71717A]">
                <p className="font-mono-light text-[11px] uppercase tracking-[0.16em] text-white">
                  Growth India — SmartMail AI Inquiries
                </p>
                <p className="mt-2">
                  Reach the engineering team at{" "}
                  <a
                    href="mailto:contact@growthindia.in"
                    className="text-[#6366F1] underline-offset-4 hover:underline"
                  >
                    contact@growthindia.in
                  </a>{" "}
                  for workspace support and inquiries.
                </p>
              </div>
            )}
          </div>
        </RevealBlock>
      </div>
    </section>
  );
}
