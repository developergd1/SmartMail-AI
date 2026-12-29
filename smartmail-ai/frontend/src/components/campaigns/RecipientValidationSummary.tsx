import type { CampaignValidationSummary } from "@/types/campaign.types";

interface RecipientValidationSummaryProps {
  summary: CampaignValidationSummary;
}

export function RecipientValidationSummary({
  summary,
}: RecipientValidationSummaryProps) {
  const cards = [
    { label: "Total Rows", value: summary.total_rows, tone: "text-white" },
    { label: "Valid Emails", value: summary.valid_emails, tone: "text-emerald-400" },
    { label: "Invalid Emails", value: summary.invalid_emails, tone: "text-rose-400" },
    { label: "Duplicates", value: summary.duplicate_emails, tone: "text-amber-300" },
    { label: "Missing Email", value: summary.missing_email, tone: "text-zinc-400" },
    { label: "Suppressed", value: summary.suppressed_emails, tone: "text-rose-300" },
  ];

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {cards.map((card) => (
          <div
            key={card.label}
            className="border border-white/10 bg-[#0A0A0A] px-3.5 py-3"
          >
            <p className="font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
              {card.label}
            </p>
            <p className={`mt-1 text-xl font-light ${card.tone}`}>
              {card.value.toLocaleString()}
            </p>
          </div>
        ))}
      </div>
      <p className="text-[11px] font-light text-[#71717A]">
        Syntax validation verifies formatting and workspace suppression rules; it does not send verification probes or guarantee mailbox deliverability.
      </p>
    </div>
  );
}
