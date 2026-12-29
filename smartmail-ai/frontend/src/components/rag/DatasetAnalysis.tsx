import { Badge } from "@/components/ui/badge";
import type { UploadedDatasetItem } from "@/types/rag.types";

interface DatasetAnalysisProps {
  dataset: UploadedDatasetItem;
}

export function DatasetAnalysis({ dataset }: DatasetAnalysisProps) {
  const { stats } = dataset;
  const topIndustries = Object.entries(stats.industries).slice(0, 6);
  const topLocations = Object.entries(stats.locations).slice(0, 6);

  return (
    <div className="border border-white/10 bg-[#0F0F11] p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-white">{dataset.filename}</p>
          <p className="text-[11px] font-light text-[#A1A1AA]">
            Columns: {dataset.headers.join(", ") || "—"}
          </p>
        </div>
        <Badge variant={dataset.mapping_uncertain ? "error" : "ok"}>
          {dataset.mapping_uncertain ? "NEEDS MAPPING" : "ANALYZED"}
        </Badge>
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6 text-xs">
        {[
          { label: "Total Rows", value: stats.total_rows, cls: "text-white" },
          { label: "Valid Emails", value: stats.valid_rows, cls: "text-emerald-400" },
          { label: "Invalid", value: stats.invalid_rows, cls: "text-rose-400" },
          { label: "Duplicates", value: stats.duplicate_rows, cls: "text-amber-300" },
          { label: "Missing Email", value: stats.missing_email_rows, cls: "text-zinc-300" },
          { label: "Companies", value: stats.unique_companies, cls: "text-indigo-300" },
        ].map((card) => (
          <div
            key={card.label}
            className="border border-white/10 bg-[#0A0A0A] px-3 py-2"
          >
            <span className="block font-mono-light text-[10px] uppercase text-[#71717A]">
              {card.label}
            </span>
            <span className={`mt-0.5 block text-lg font-light ${card.cls}`}>
              {card.value}
            </span>
          </div>
        ))}
      </div>

      {(topIndustries.length > 0 || topLocations.length > 0) && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
          {topIndustries.length > 0 && (
            <div className="space-y-1.5">
              <p className="font-mono-light text-[10px] uppercase text-[#71717A]">
                By Industry
              </p>
              <div className="flex flex-wrap gap-1.5">
                {topIndustries.map(([ind, count]) => (
                  <Badge key={ind} variant="neutral">
                    {ind}: {count}
                  </Badge>
                ))}
              </div>
            </div>
          )}
          {topLocations.length > 0 && (
            <div className="space-y-1.5">
              <p className="font-mono-light text-[10px] uppercase text-[#71717A]">
                By Location
              </p>
              <div className="flex flex-wrap gap-1.5">
                {topLocations.map(([loc, count]) => (
                  <Badge key={loc} variant="neutral">
                    {loc}: {count}
                  </Badge>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
