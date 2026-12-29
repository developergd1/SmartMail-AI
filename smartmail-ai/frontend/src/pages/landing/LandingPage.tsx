import { useEffect } from "react";
import { useLocation } from "react-router-dom";

import { IntroOverlay } from "@/components/animations/IntroOverlay";
import { CapabilitiesSection } from "@/pages/landing/sections/CapabilitiesSection";
import { ClosingCtaSection } from "@/pages/landing/sections/ClosingCtaSection";
import { FaqSection } from "@/pages/landing/sections/FaqSection";
import { FeaturesSection } from "@/pages/landing/sections/FeaturesSection";
import { HeroSection } from "@/pages/landing/sections/HeroSection";
import { WorkflowSpectrumSection } from "@/pages/landing/sections/WorkflowSpectrumSection";

export function LandingPage() {
  const { hash, key } = useLocation();

  useEffect(() => {
    if (!hash) {
      return;
    }
    const id = hash.replace(/^#/, "");
    const el = document.getElementById(id);
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth" });
    }
  }, [hash, key]);

  return (
    <>
      <IntroOverlay />
      <HeroSection />
      <FeaturesSection />
      <WorkflowSpectrumSection />
      <CapabilitiesSection />
      <FaqSection />
      <ClosingCtaSection />
    </>
  );
}
