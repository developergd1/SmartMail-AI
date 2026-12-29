import { useCallback, useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { previewCampaignEmail } from "@/services/campaign.service";
import type { CampaignPreviewData } from "@/types/campaign.types";

interface PersonalizationPreviewProps {
  campaignId: string;
  refreshTrigger: number;
}

export function PersonalizationPreview({
  campaignId,
  refreshTrigger,
}: PersonalizationPreviewProps) {
  const [index, setIndex] = useState(0);
  const [preview, setPreview] = useState<CampaignPreviewData | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPreview = useCallback(
    async (targetIdx: number) => {
      setIsLoading(true);
      setError(null);
      try {
        const res = await previewCampaignEmail(campaignId, targetIdx);
        setPreview(res.data);
        setIndex(res.data.index);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to render preview."
        );
      } finally {
        setIsLoading(false);
      }
    },
    [campaignId]
  );

  useEffect(() => {
    void loadPreview(index);
  }, [campaignId, refreshTrigger]); // eslint-disable-line react-hooks/exhaustive-deps

  const recipient = preview?.recipient ?? null;

  return (
    <div className="border border-white/10 bg-[#0F0F11] p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-normal text-white">
            Personalized Recipient Preview
          </h3>
          <p className="text-xs font-light text-[#A1A1AA]">
            Step through selected valid recipients to verify placeholders and HTML safety.
          </p>
        </div>

        {preview && preview.total_valid_selected > 0 && (
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isLoading || index <= 0}
              onClick={() => void loadPreview(Math.max(0, index - 1))}
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Previous Recipient
            </Button>
            <span className="font-mono-light text-[11px] text-[#A1A1AA]">
              {index + 1} / {preview.total_valid_selected}
            </span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={
                isLoading || index >= preview.total_valid_selected - 1
              }
              onClick={() => void loadPreview(index + 1)}
            >
              Next Recipient
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        )}
      </div>

      {error && (
        <Alert variant="error" className="text-xs">
          {error}
        </Alert>
      )}

      {preview && preview.unresolved_placeholders.length > 0 && (
        <Alert variant="error" className="text-xs">
          Unresolved placeholders found:{" "}
          {preview.unresolved_placeholders.map((p) => `{{${p}}}`).join(", ")}.
          Add a fallback like {"{{name | default: \"there\"}}"}.
        </Alert>
      )}

      {!recipient ? (
        <p className="text-xs font-light text-[#71717A]">
          Import and validate at least one recipient to preview personalized emails.
        </p>
      ) : (
        <div className="border border-white/10 bg-[#0A0A0A] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
            <div>
              <p className="text-xs font-light text-[#71717A]">
                To:{" "}
                <span className="text-white">{recipient.recipient_email}</span>
                {recipient.recipient_name ? ` (${recipient.recipient_name})` : ""}
              </p>
              <p className="mt-1 text-sm font-normal text-white">
                Subject: {recipient.rendered_subject || "(Empty subject)"}
              </p>
            </div>
            <Badge variant="neutral">
              {recipient.body_format.toUpperCase()}
            </Badge>
          </div>

          {recipient.body_format === "html" ? (
            <iframe
              sandbox=""
              title={`Email preview for ${recipient.recipient_email}`}
              srcDoc={`<!doctype html><html><body style="font-family:sans-serif;background:#ffffff;color:#111827;padding:16px;margin:0;line-height:1.5;">${recipient.rendered_body}</body></html>`}
              className="h-64 w-full border border-white/10 bg-white"
            />
          ) : (
            <pre className="whitespace-pre-wrap text-xs font-light text-white">
              {recipient.rendered_body}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
