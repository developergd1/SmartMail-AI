import { useEffect, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { Sparkles } from "lucide-react";

import {
  type ComposeDraftPrefill,
  EmailComposer,
} from "@/components/email/EmailComposer";
import { Button } from "@/components/ui/button";
import { useAiAssistant } from "@/contexts/AiAssistantContext";
import type { AiTransferredDraft } from "@/types/email.types";

const AI_DRAFT_STORAGE_KEY = "smartmail_ai_draft";

export function ComposePage() {
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const { openDrawer, appliedDraft, clearAppliedDraft } = useAiAssistant();
  const [initialDraft, setInitialDraft] = useState<AiTransferredDraft | null>(
    null
  );
  const composeDraft = (
    location.state as { composeDraft?: ComposeDraftPrefill } | null
  )?.composeDraft ?? null;

  useEffect(() => {
    if (searchParams.get("ai") === "1") {
      openDrawer();
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, setSearchParams, openDrawer]);

  useEffect(() => {
    if (appliedDraft && (appliedDraft.subject || appliedDraft.body)) {
      setInitialDraft(appliedDraft);
      clearAppliedDraft();
    }
  }, [appliedDraft, clearAppliedDraft]);

  useEffect(() => {
    const stateDraft = (location.state as { aiDraft?: AiTransferredDraft } | null)
      ?.aiDraft;
    if (stateDraft && (stateDraft.subject || stateDraft.body)) {
      setInitialDraft(stateDraft);
      return;
    }

    try {
      const raw = window.sessionStorage.getItem(AI_DRAFT_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as AiTransferredDraft;
        if (parsed && (parsed.subject || parsed.body)) {
          setInitialDraft(parsed);
        }
        window.sessionStorage.removeItem(AI_DRAFT_STORAGE_KEY);
      }
    } catch {
      // Ignore invalid or inaccessible sessionStorage.
    }
  }, [location.state]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border border-white/10 bg-[#0F0F11] p-4 sm:flex-row sm:items-center sm:p-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Compose Email
          </h1>
          <p className="mt-1.5 text-sm font-normal text-[#A1A1AA]">
            Select an account, add recipients, upload or attach documents, or generate with AI.
          </p>
        </div>

        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={openDrawer}
          className="w-full shrink-0 justify-center border-[#6366F1]/50 hover:border-[#6366F1] sm:w-auto"
        >
          <Sparkles className="h-4 w-4 text-[#6366F1]" />
          AI Email Assistant
        </Button>
      </div>

      <EmailComposer initialDraft={initialDraft} composeDraft={composeDraft} />
    </div>
  );
}
