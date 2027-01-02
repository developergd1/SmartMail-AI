import { Link, useNavigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";

import { AnimatedHeadline } from "@/components/animations/AnimatedHeadline";
import { WebGLRibbonsCanvas } from "@/components/animations/WebGLRibbonsCanvas";
import { GrowthIndiaLogo } from "@/components/common/BrandMark";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";

export function HeroSection() {
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();

  const scrollToFeatures = () => {
    navigate("/#features", { replace: true });
    const el = document.getElementById("features");
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth" });
    }
  };

  return (
    <section
      id="product"
      className="relative flex min-h-screen items-center overflow-hidden border-b border-white/10 pt-16"
    >
      <WebGLRibbonsCanvas />

      {/* Dark veil preserving text contrast */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_50%_40%,rgba(10,10,10,0.48)_0%,rgba(10,10,10,0.88)_72%,#0A0A0A_100%)]"
      />

      <div className="relative z-10 mx-auto w-full max-w-[1320px] px-6 py-24 sm:px-8">
        <div className="mx-auto flex max-w-4xl flex-col items-center text-center">
          {/* Centered Growth India Top Title Logo */}
          <div className="mb-8 flex flex-col items-center gap-3">
            <GrowthIndiaLogo size="hero" />
            <div className="growth-brand-rule h-[2px] w-28" aria-hidden="true" />
            <span className="font-mono-light text-[11px] uppercase tracking-[0.26em] text-[#0CAEC0]">
              SmartMail AI &bull; Powered by Growth India
            </span>
          </div>

          <AnimatedHeadline
            lines={["Your Emails.", "Intelligently Managed."]}
            className="text-4xl font-medium leading-[1.08] tracking-[-0.03em] text-white sm:text-6xl lg:text-[4.25rem]"
          />

          <p className="mt-7 max-w-xl text-base font-normal leading-relaxed text-white/85 sm:text-lg">
            Create professional emails, streamline communication and share
            documents with the power of AI — all from one intelligent workspace.
          </p>

          <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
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
              onClick={scrollToFeatures}
            >
              Explore Features
            </Button>
          </div>
        </div>
      </div>
    </section>
  );
}
