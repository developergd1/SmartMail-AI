import { Badge } from "@/components/ui/badge";
import type { RetrievedChunkItem } from "@/types/rag.types";

interface RetrievalResultsProps {
  results: RetrievedChunkItem[];
  backend?: string;
}

export function RetrievalResults({ results, backend }: RetrievalResultsProps) {
  if (results.length === 0) {
    return (
      <p className="text-xs font-light text-[#71717A]">
        No matching knowledge chunks retrieved.
      </p>
    );
  }

  return (
    <div className="space-y-2.5">
      {backend && (
        <p className="font-mono-light text-[10px] uppercase tracking-wider text-[#71717A]">
          Vector Backend: {backend}
        </p>
      )}
      {results.map((item) => (
        <div
          key={item.chunk_id}
          className="border border-white/10 bg-[#0A0A0A] p-3 space-y-1.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-white">
              {item.source_filename}
            </span>
            <div className="flex items-center gap-1.5">
              <Badge variant="accent">Score {item.score.toFixed(2)}</Badge>
              <Badge variant="neutral">Chunk #{item.chunk_index}</Badge>
            </div>
          </div>
          <p className="text-xs font-light leading-relaxed text-[#D4D4D8]">
            {item.content}
          </p>
        </div>
      ))}
    </div>
  );
}
