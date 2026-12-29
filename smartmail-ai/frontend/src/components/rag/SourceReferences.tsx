import { BookOpen } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { RetrievedChunkItem } from "@/types/rag.types";

interface SourceReferencesProps {
  sources: RetrievedChunkItem[];
}

export function SourceReferences({ sources }: SourceReferencesProps) {
  if (sources.length === 0) return null;

  return (
    <div className="space-y-2 border-t border-white/10 pt-3">
      <p className="flex items-center gap-1.5 font-mono-light text-[10px] uppercase tracking-wider text-[#A1A1AA]">
        <BookOpen className="h-3.5 w-3.5 text-[#6366F1]" />
        Retrieved Source References ({sources.length})
      </p>
      <div className="flex flex-wrap gap-1.5">
        {sources.map((src) => (
          <Badge key={src.chunk_id} variant="neutral">
            {src.source_filename} (chunk #{src.chunk_index}, score {src.score.toFixed(2)})
          </Badge>
        ))}
      </div>
    </div>
  );
}
