import { EmailWorkflowAnimation } from "@/components/animations/EmailWorkflowAnimation";
import { RevealBlock } from "@/components/animations/RevealBlock";

export function WorkflowSpectrumSection() {
  return (
    <section
      id="how-it-works"
      className="border-b border-white/10 bg-[#0A0A0A] py-24 sm:py-28"
    >
      <div className="mx-auto max-w-[1320px] px-6 sm:px-8">
        <RevealBlock>
          <div className="mb-10 flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
            <div>
              <h2 className="text-3xl font-medium tracking-[-0.02em] text-white sm:text-4xl">
                From Prompt to Dispatched Thread
              </h2>
            </div>
            <p className="max-w-lg text-base font-normal leading-relaxed text-[#D4D4D8]">
              See how SmartMail AI brings drafting, refinement, document
              attachments and multi-recipient delivery together in one workflow.
            </p>
          </div>
        </RevealBlock>

        <RevealBlock>
          <EmailWorkflowAnimation />
        </RevealBlock>
      </div>
    </section>
  );
}
