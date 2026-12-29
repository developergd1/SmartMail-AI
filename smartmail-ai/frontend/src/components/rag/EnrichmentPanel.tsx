import { useState } from "react";
import { Globe, Loader2 } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { enrichCompanyOrDataset } from "@/services/enrichment.service";
import type { EnrichmentRecordItem } from "@/types/rag.types";

interface EnrichmentPanelProps {
  datasetId: string | null;
  enrichments: EnrichmentRecordItem[];
  onEnriched: (items: EnrichmentRecordItem[]) => void;
}

export function EnrichmentPanel({
  datasetId,
  enrichments,
  onEnriched,
}: EnrichmentPanelProps) {
  const [companyName, setCompanyName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleEnrich = async () => {
    setError(null);
    setIsLoading(true);
    try {
      const res = await enrichCompanyOrDataset({
        dataset_id: datasetId,
        company_name: companyName.trim() || null,
        website_url: websiteUrl.trim() || null,
        max_companies: 5,
      });
      onEnriched(res.data);
      setCompanyName("");
      setWebsiteUrl("");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Public company research failed."
      );
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="border border-white/10 bg-[#0F0F11] p-4 space-y-3">
      <div className="flex items-center gap-2">
        <Globe className="h-4 w-4 text-[#6366F1]" />
        <h3 className="text-sm font-medium text-white">
          Public Web Research & Company Enrichment
        </h3>
      </div>
      <p className="text-xs font-light text-[#A1A1AA]">
        Respects robots.txt, blocks private IPs, and caches verified public summaries with source URLs.
      </p>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        <Input
          placeholder="Company name (or leave blank for dataset)"
          value={companyName}
          onChange={(e) => setCompanyName(e.target.value)}
        />
        <Input
          placeholder="Official website URL (https://...)"
          value={websiteUrl}
          onChange={(e) => setWebsiteUrl(e.target.value)}
        />
        <Button
          type="button"
          variant="outline"
          disabled={isLoading || (!datasetId && !companyName.trim())}
          onClick={() => void handleEnrich()}
        >
          {isLoading ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Globe className="h-3.5 w-3.5" />
          )}
          {isLoading ? "Researching..." : "Enrich Public Info"}
        </Button>
      </div>

      {error && (
        <Alert variant="error" className="text-xs">
          {error}
        </Alert>
      )}

      {enrichments.length > 0 && (
        <div className="space-y-2">
          {enrichments.map((item) => (
            <div
              key={item.id}
              className="border border-white/10 bg-[#0A0A0A] p-3 text-xs space-y-1"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-white">{item.company_name}</span>
                <div className="flex items-center gap-1.5">
                  <Badge
                    variant={
                      item.verification_status === "verified"
                        ? "ok"
                        : item.verification_status === "partial"
                          ? "accent"
                          : "error"
                    }
                  >
                    {item.verification_status.toUpperCase()}
                  </Badge>
                  {item.cached && <Badge variant="neutral">CACHED</Badge>}
                </div>
              </div>
              {Boolean(item.enriched_data?.description) && (
                <p className="text-[#D4D4D8]">
                  {String(item.enriched_data.description)}
                </p>
              )}
              {item.source_urls.length > 0 && (
                <p className="font-mono-light text-[11px] text-[#818CF8]">
                  Source: {item.source_urls[0]}
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
