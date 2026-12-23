import { useState } from "react";
import { Paperclip, Send, X } from "lucide-react";

import { AttachmentSelectorModal } from "@/components/documents/AttachmentSelectorModal";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ValidatedAttachmentItem } from "@/types/document";
import { formatFileSize } from "@/utils/file";

export function ComposePage() {
  const [recipients, setRecipients] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [selectorOpen, setSelectorOpen] = useState(false);
  const [attachments, setAttachments] = useState<ValidatedAttachmentItem[]>([]);

  const handleRemoveAttachment = (documentId: string) => {
    setAttachments((prev) =>
      prev.filter((item) => item.document_id !== documentId)
    );
  };

  return (
    <div className="space-y-6">
      <div className="border border-white/10 bg-[#0F0F11] p-6">
        <div className="flex flex-wrap items-center gap-3">
          <p className="font-mono-light text-[11px] uppercase tracking-[0.18em] text-[#71717A]">
            03 // COMPOSE EMAIL
          </p>
          <Badge variant="accent">Phase 5 Attachments Ready</Badge>
        </div>
        <h1 className="mt-2 text-2xl font-light tracking-tight text-white">
          Compose Email
        </h1>
        <p className="mt-1.5 text-sm font-light text-[#A1A1AA]">
          Draft your email structure and attach verified documents from your
          workspace. Actual email delivery will be enabled in Phase 7.
        </p>
      </div>

      <Alert className="text-xs">
        Attachment selection and backend workspace ownership validation are
        active. Outbound email transmission and attachment delivery belong to
        Phase 7 and are currently disabled.
      </Alert>

      <div className="border border-white/10 bg-[#0F0F11] p-6 space-y-5">
        <div className="space-y-2">
          <Label htmlFor="compose-recipients">Recipients</Label>
          <Input
            id="compose-recipients"
            value={recipients}
            onChange={(e) => setRecipients(e.target.value)}
            placeholder="recipient@company.com, team@company.com"
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="compose-subject">Subject</Label>
          <Input
            id="compose-subject"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            placeholder="Quarterly update & attached proposal"
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="compose-body">Message</Label>
          <textarea
            id="compose-body"
            rows={7}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Write your message..."
            className="w-full border border-white/10 bg-[#0A0A0A] px-3.5 py-2.5 text-sm font-light text-white placeholder:text-[#71717A] focus:border-[#6366F1] focus:outline-none"
          />
        </div>

        <div className="border-t border-white/10 pt-5 space-y-4">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div>
              <p className="text-sm font-normal text-white">
                Attached Documents ({attachments.length})
              </p>
              <p className="text-xs font-light text-[#A1A1AA]">
                Select verified available files from your SmartMail AI document
                library.
              </p>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setSelectorOpen(true)}
            >
              <Paperclip className="h-3.5 w-3.5" />
              Attach Document
            </Button>
          </div>

          {attachments.length > 0 && (
            <ul
              aria-label="Selected email attachments"
              className="divide-y divide-white/[0.06] border border-white/10 bg-[#0A0A0A]"
            >
              {attachments.map((item) => (
                <li
                  key={item.document_id}
                  className="flex items-center justify-between gap-3 px-4 py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-light text-white">
                      {item.original_filename}
                    </p>
                    <p className="mt-0.5 font-mono-light text-[11px] text-[#71717A]">
                      .{item.file_extension.toUpperCase()} •{" "}
                      {formatFileSize(item.file_size)}
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-label={`Remove ${item.original_filename}`}
                    onClick={() => handleRemoveAttachment(item.document_id)}
                  >
                    <X className="h-3.5 w-3.5" />
                    Remove
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="flex justify-end border-t border-white/10 pt-5">
          <Button type="button" disabled title="Email sending will be available in Phase 7">
            <Send className="h-3.5 w-3.5" />
            Send Email (Phase 7)
          </Button>
        </div>
      </div>

      <AttachmentSelectorModal
        isOpen={selectorOpen}
        selectedAttachments={attachments}
        onClose={() => setSelectorOpen(false)}
        onConfirm={(validated) => setAttachments(validated)}
      />
    </div>
  );
}
