import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";

import type { AiTransferredDraft } from "@/types/email.types";

interface AiAssistantContextValue {
  drawerOpen: boolean;
  openDrawer: () => void;
  closeDrawer: () => void;
  appliedDraft: AiTransferredDraft | null;
  applyDraftToCompose: (draft: AiTransferredDraft) => void;
  clearAppliedDraft: () => void;
}

const AiAssistantContext = createContext<AiAssistantContextValue | undefined>(
  undefined
);

export function AiAssistantProvider({ children }: { children: ReactNode }) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [appliedDraft, setAppliedDraft] = useState<AiTransferredDraft | null>(
    null
  );

  const openDrawer = useCallback(() => setDrawerOpen(true), []);
  const closeDrawer = useCallback(() => setDrawerOpen(false), []);
  const applyDraftToCompose = useCallback((draft: AiTransferredDraft) => {
    setAppliedDraft(draft);
  }, []);
  const clearAppliedDraft = useCallback(() => setAppliedDraft(null), []);

  return (
    <AiAssistantContext.Provider
      value={{
        drawerOpen,
        openDrawer,
        closeDrawer,
        appliedDraft,
        applyDraftToCompose,
        clearAppliedDraft,
      }}
    >
      {children}
    </AiAssistantContext.Provider>
  );
}

export function useAiAssistant(): AiAssistantContextValue {
  const ctx = useContext(AiAssistantContext);
  const [fallbackOpen, setFallbackOpen] = useState(false);
  const [fallbackDraft, setFallbackDraft] = useState<AiTransferredDraft | null>(
    null
  );

  if (ctx) {
    return ctx;
  }

  return {
    drawerOpen: fallbackOpen,
    openDrawer: () => setFallbackOpen(true),
    closeDrawer: () => setFallbackOpen(false),
    appliedDraft: fallbackDraft,
    applyDraftToCompose: (draft) => setFallbackDraft(draft),
    clearAppliedDraft: () => setFallbackDraft(null),
  };
}
