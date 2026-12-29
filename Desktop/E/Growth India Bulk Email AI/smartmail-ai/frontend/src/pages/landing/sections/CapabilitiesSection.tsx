import { RevealBlock } from "@/components/animations/RevealBlock";
import { PLATFORM_CAPABILITIES } from "@/constants/landing";

export function CapabilitiesSection() {
  return (
    <section className="border-b border-white/10 bg-[#0F0F11] py-24">
      <div className="mx-auto max-w-[1320px] px-6 sm:px-8">
        <RevealBlock>
          <div className="mb-12">
            <p className="font-mono-light text-[11px] uppercase tracking-[0.24em] text-[#6366F1]">
              WORKSPACE CAPABILITIES
            </p>
            <h2 className="mt-3 text-3xl font-light tracking-[-0.02em] text-white sm:text-4xl">
              Built for Multi-Tenant Teams
            </h2>
          </div>
        </RevealBlock>

        <div className="grid grid-cols-1 border-l border-t border-white/10 xs:grid-cols-2 lg:grid-cols-4">
          {PLATFORM_CAPABILITIES.map((cap) => (
            <RevealBlock
              key={cap.code}
              className="border-b border-r border-white/10 bg-[#0A0A0A] p-7"
            >
              <span className="font-mono-light text-[11px] uppercase tracking-[0.18em] text-[#6366F1]">
                {cap.code}
              </span>
              <h3 className="mt-4 text-lg font-normal tracking-tight text-white">
                {cap.title}
              </h3>
              <p className="mt-3 text-sm font-light leading-relaxed text-[#71717A]">
                {cap.detail}
              </p>
            </RevealBlock>
          ))}
        </div>
      </div>
    </section>
  );
}
