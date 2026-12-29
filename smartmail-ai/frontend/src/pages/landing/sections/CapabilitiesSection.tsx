import { RevealBlock } from "@/components/animations/RevealBlock";
import { PLATFORM_CAPABILITIES } from "@/constants/landing";

export function CapabilitiesSection() {
  return (
    <section className="border-b border-white/10 bg-[#0F0F11] py-24">
      <div className="mx-auto max-w-[1320px] px-6 sm:px-8">
        <RevealBlock>
          <div className="mb-10">
            <h2 className="text-3xl font-medium tracking-[-0.02em] text-white sm:text-4xl">
              Built for Multi-Tenant Teams
            </h2>
          </div>
        </RevealBlock>

        <div className="grid grid-cols-1 border-l border-t border-white/15 xs:grid-cols-2 lg:grid-cols-4">
          {PLATFORM_CAPABILITIES.map((cap) => (
            <RevealBlock
              key={cap.code}
              className="border-b border-r border-white/15 bg-[#0A0A0A] p-7"
            >
              <h3 className="text-xl font-medium tracking-tight text-white">
                {cap.title}
              </h3>
              <p className="mt-3 text-base font-normal leading-relaxed text-[#D4D4D8]">
                {cap.detail}
              </p>
            </RevealBlock>
          ))}
        </div>
      </div>
    </section>
  );
}
