import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { DatasetRecipientPage } from "@/types/rag.types";

interface DatasetPreviewProps {
  pageData: DatasetRecipientPage | null;
  onPageChange: (page: number) => void;
}

export function DatasetPreview({ pageData, onPageChange }: DatasetPreviewProps) {
  if (!pageData || pageData.items.length === 0) {
    return (
      <div className="border border-white/10 bg-[#0A0A0A] p-4 text-xs text-[#71717A]">
        No structured recipients match the current filter.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto border border-white/10 bg-[#0A0A0A]">
        <table className="w-full text-left text-xs font-light text-[#A1A1AA]">
          <thead className="border-b border-white/10 bg-[#18181B] font-mono-light text-[10px] uppercase text-[#71717A]">
            <tr>
              <th className="px-3 py-2">Name</th>
              <th className="px-3 py-2">Email</th>
              <th className="px-3 py-2">Company</th>
              <th className="px-3 py-2">Designation</th>
              <th className="px-3 py-2">Industry</th>
              <th className="px-3 py-2">Location</th>
              <th className="px-3 py-2">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.06]">
            {pageData.items.map((row) => (
              <tr key={row.id}>
                <td className="px-3 py-2 text-white">{row.name || "—"}</td>
                <td className="px-3 py-2 font-mono-light text-[11px]">
                  {row.email || "—"}
                </td>
                <td className="px-3 py-2">{row.company || "—"}</td>
                <td className="px-3 py-2">{row.designation || "—"}</td>
                <td className="px-3 py-2">{row.industry || "—"}</td>
                <td className="px-3 py-2">{row.location || "—"}</td>
                <td className="px-3 py-2">
                  <Badge
                    variant={
                      row.validation_status === "valid"
                        ? "ok"
                        : row.validation_status === "duplicate"
                          ? "neutral"
                          : "error"
                    }
                  >
                    {row.validation_status.toUpperCase()}
                  </Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {pageData.total_pages > 1 && (
        <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
          <span>
            Page {pageData.page} of {pageData.total_pages} ({pageData.total} rows)
          </span>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={pageData.page <= 1}
              onClick={() => onPageChange(pageData.page - 1)}
            >
              Previous
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={pageData.page >= pageData.total_pages}
              onClick={() => onPageChange(pageData.page + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
