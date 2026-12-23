import { RevealBlock } from "@/components/animations/RevealBlock";
import { WorkflowSpectrumCanvas } from "@/components/animations/WorkflowSpectrumCanvas";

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
              <p className="font-mono-light text-[11px] uppercase tracking-[0.24em] text-[#6366F1]">
                INTELLIGENT EMAIL WORKFLOW
              </p>
              <h2 className="mt-3 text-3xl font-light tracking-[-0.02em] text-white sm:text-4xl">
                From Prompt to Dispatched Thread
              </h2>
            </div>
            <p className="max-w-md text-sm font-light text-[#71717A]">
              An illustrative signal representation of how SmartMail AI aligns
              drafting, refinement, document attachments, and multi-recipient
              delivery inside one sequence.
            </p>
          </div>
        </RevealBlock>

        <RevealBlock>
          <WorkflowSpectrumCanvas />
        </RevealBlock>
      </div>
    </section>
  );
}
