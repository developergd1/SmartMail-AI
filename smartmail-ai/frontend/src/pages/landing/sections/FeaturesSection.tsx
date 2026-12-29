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
          <div className="flex flex-col justify-between gap-6 border-b border-white/10 pb-8 lg:flex-row lg:items-end">
            <div>
              <h2 className="text-3xl font-medium tracking-[-0.02em] text-white sm:text-4xl">
                Core Workspace Modules
              </h2>
            </div>
            <p className="max-w-lg text-base font-normal leading-relaxed text-[#D4D4D8]">
              Four focused subsystems built to unify AI drafting, multi-account
              composition, document sharing, and delivery visibility.
            </p>
          </div>
        </RevealBlock>

        <div className="mt-10 grid grid-cols-1 border-l border-t border-white/15 xs:grid-cols-2 lg:grid-cols-4">
          {PLATFORM_FEATURES.map((feature) => (
            <RevealBlock
              key={feature.index}
              className="flex flex-col border-b border-r border-white/15 bg-[#0F0F11]"
            >
              <FeatureAnimation type={feature.animationKey} />
              <div className="flex flex-1 flex-col justify-between p-6">
                <div>
                  <h3 className="text-xl font-medium tracking-tight text-white">
                    {feature.title}
                  </h3>
                  <p className="mt-3 text-base font-normal leading-relaxed text-[#D4D4D8]">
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
