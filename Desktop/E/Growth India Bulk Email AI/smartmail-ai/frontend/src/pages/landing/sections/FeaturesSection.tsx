import { FeatureAnimation } from "@/components/animations/FeatureCanvases";
import { RevealBlock } from "@/components/animations/RevealBlock";
import { PLATFORM_FEATURES } from "@/constants/landing";

export function FeaturesSection() {
  return (
    <section
      id="features"
      className="border-b border-white/10 bg-[#0A0A0A] py-24 sm:py-28"
    >
      <div className="mx-auto max-w-[1320px] px-6 sm:px-8">
        <RevealBlock>
          <div className="flex flex-col justify-between gap-6 border-b border-white/10 pb-10 lg:flex-row lg:items-end">
            <div>
              <p className="font-mono-light text-[11px] uppercase tracking-[0.24em] text-[#6366F1]">
                PLATFORM ARCHITECTURE
              </p>
              <h2 className="mt-3 text-3xl font-light tracking-[-0.02em] text-white sm:text-4xl">
                Core Workspace Modules
              </h2>
            </div>
            <p className="max-w-md text-sm font-light text-[#71717A]">
              Four focused subsystems built to unify AI drafting, multi-account
              composition, document sharing, and delivery visibility.
            </p>
          </div>
        </RevealBlock>

        <div className="mt-12 grid grid-cols-1 border-l border-t border-white/10 xs:grid-cols-2 lg:grid-cols-4">
          {PLATFORM_FEATURES.map((feature) => (
            <RevealBlock
              key={feature.index}
              className="flex flex-col border-b border-r border-white/10 bg-[#0F0F11]"
            >
              <FeatureAnimation type={feature.animationKey} />
              <div className="flex flex-1 flex-col justify-between p-6">
                <div>
                  <span className="font-mono-light text-xs tracking-[0.18em] text-[#6366F1]">
                    {feature.index}
                  </span>
                  <h3 className="mt-3 text-lg font-normal tracking-tight text-white">
                    {feature.title}
                  </h3>
                  <p className="mt-2.5 text-sm font-light leading-relaxed text-[#71717A]">
                    {feature.description}
                  </p>
                </div>
              </div>
            </RevealBlock>
          ))}
        </div>
      </div>
    </section>
  );
}
