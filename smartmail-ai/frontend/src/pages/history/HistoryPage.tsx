import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Plus } from "lucide-react";

import { EmailDetailModal } from "@/components/history/EmailDetailModal";
import { EmailHistoryFilters } from "@/components/history/EmailHistoryFilters";
import { EmailHistoryList } from "@/components/history/EmailHistoryList";
import { EmailHistoryStats } from "@/components/history/EmailHistoryStats";
import { Alert } from "@/components/ui/alert";
import { useEmailHistory } from "@/hooks/useEmailHistory";
import { listEmailAccounts } from "@/services/emailAccount.service";
import type { EmailAccount } from "@/types/emailAccount";
import type { EmailHistoryDetailItem } from "@/types/emailHistory.types";

export function HistoryPage() {
  const navigate = useNavigate();
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);

  const {
    query,
    data,
    isLoading,
    error,
    selectedDetail,
    isDetailLoading,
    detailError,
    isMutating,
    updateQuery,
    refresh,
    openDetail,
    closeDetail,
    refreshDelivery,
    deleteRecord,
  } = useEmailHistory();

  useEffect(() => {
    let active = true;
    listEmailAccounts()
      .then((res) => {
        if (active) setAccounts(res.data || []);
      })
      .catch(() => {
        // Account filter dropdown remains graceful if accounts fail to load.
      });
    return () => {
      active = false;
    };
  }, []);

  const handleOpenInCompose = (detail: EmailHistoryDetailItem) => {
    closeDetail();
    navigate("/compose", {
      state: {
        composeDraft: {
          draftId: detail.status === "draft" ? detail.email_id : undefined,
          emailAccountId: detail.email_account_id ?? "",
          to: detail.to,
          cc: detail.cc,
          bcc: detail.bcc ?? [],
          subject: detail.subject === "(No Subject)" ? "" : detail.subject,
          body: detail.body_content,
          bodyType: detail.body_type,
          attachments: detail.attachments.map((att) => ({
            document_id: att.document_id,
            original_filename: att.filename,
            file_extension: att.filename.includes(".")
              ? att.filename.split(".").pop()?.toLowerCase() ?? "bin"
              : "bin",
            mime_type: att.mime_type,
            file_size: att.size,
            document_status: "available" as const,
          })),
        },
      },
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border border-white/10 bg-[#0F0F11] p-4 sm:flex-row sm:items-center sm:p-6">
        <div>
          <h1 className="text-2xl font-medium tracking-tight text-white">
            Email History
          </h1>
          <p className="mt-1.5 text-sm font-normal text-[#A1A1AA]">
            Track sent emails, manage drafts, and inspect delivery status.
          </p>
        </div>
        <Link
          to="/compose"
          className="inline-flex w-full items-center justify-center gap-2 border border-[#6366F1] bg-[#6366F1] px-4 py-2.5 text-xs font-medium text-white transition-colors hover:bg-[#5558E6] sm:w-auto"
        >
          <Plus className="h-3.5 w-3.5" />
          Compose Email
        </Link>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      <EmailHistoryStats
        counts={data?.counts}
        activeStatus={query.status}
        onSelectStatus={(status) => updateQuery({ status })}
      />

      <EmailHistoryFilters
        query={query}
        accounts={accounts}
        isLoading={isLoading}
        onUpdate={updateQuery}
        onRefresh={() => void refresh()}
      />

      <EmailHistoryList
        data={data}
        isLoading={isLoading}
        onPageChange={(page) => updateQuery({ page })}
        onSelectEmail={(item) => void openDetail(item.email_id)}
      />

      <EmailDetailModal
        detail={selectedDetail}
        isLoading={isDetailLoading}
        isMutating={isMutating}
        error={detailError}
        onClose={closeDetail}
        onEditInCompose={handleOpenInCompose}
        onRefreshDelivery={(id) => void refreshDelivery(id)}
        onDelete={(id) => void deleteRecord(id)}
      />
    </div>
  );
}
