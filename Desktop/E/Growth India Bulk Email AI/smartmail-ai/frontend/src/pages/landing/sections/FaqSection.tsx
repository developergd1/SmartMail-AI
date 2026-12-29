import { RevealBlock } from "@/components/animations/RevealBlock";
import { FAQ_ITEMS } from "@/constants/landing";

export function FaqSection() {
  return (
    <section
      id="about"
      className="border-b border-white/10 bg-[#0A0A0A] py-24 sm:py-28"
    >
      <div className="mx-auto max-w-[1320px] px-6 sm:px-8">
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-12">
          <RevealBlock className="lg:col-span-4">
            <p className="font-mono-light text-[11px] uppercase tracking-[0.24em] text-[#6366F1]">
              FREQUENTLY ASKED QUESTIONS
            </p>
            <h2 className="mt-3 text-3xl font-light tracking-[-0.02em] text-white sm:text-4xl">
              Platform Fundamentals
            </h2>
            <p className="mt-4 text-sm font-light leading-relaxed text-[#71717A]">
              Key details on workspace isolation, AI email assistance,
              connected mail accounts, and document attachments.
            </p>
          </RevealBlock>

          <div className="border-t border-white/10 lg:col-span-8">
            {FAQ_ITEMS.map((item, idx) => (
              <details
                key={item.question}
                className="faq-item group border-b border-white/10"
              >
                <summary className="flex cursor-pointer items-center justify-between gap-6 py-6 text-left text-base font-normal text-white transition-colors hover:text-[#6366F1]">
                  <span className="flex items-baseline gap-4">
                    <span className="font-mono-light text-xs text-[#71717A]">
                      0{idx + 1}
                    </span>
                    <span>{item.question}</span>
                  </span>

                  <span
                    className="relative flex h-4 w-4 shrink-0 items-center justify-center"
                    aria-hidden="true"
                  >
                    <span className="h-px w-3.5 bg-white/80" />
                    <span className="faq-icon-vertical absolute h-3.5 w-px bg-white/80" />
                  </span>
                </summary>
                <div className="pb-6 pl-8 pr-6 text-sm font-light leading-relaxed text-[#71717A]">
                  {item.answer}
                </div>
              </details>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
