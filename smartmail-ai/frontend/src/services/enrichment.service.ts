import { apiRequest } from "@/services/api";
import type { EnrichmentRecordItem } from "@/types/rag.types";

export function enrichCompanyOrDataset(payload: {
  dataset_id?: string | null;
  company_name?: string | null;
  website_url?: string | null;
  max_companies?: number;
  force_refresh?: boolean;
}): Promise<{ success: boolean; data: EnrichmentRecordItem[] }> {
  return apiRequest("/rag/enrich", {
    method: "POST",
    timeoutMs: 45000,
    body: JSON.stringify(payload),
  });
}

export function listEnrichments(
  datasetId?: string
): Promise<{ success: boolean; data: EnrichmentRecordItem[] }> {
  const qs = datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : "";
  return apiRequest(`/rag/enrichments${qs}`);
}
