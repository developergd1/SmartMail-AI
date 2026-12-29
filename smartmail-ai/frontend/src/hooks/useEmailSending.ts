import { useCallback, useEffect, useRef, useState } from "react";

import {
  cancelScheduledEmail,
  getBulkEmailStatus,
  getSendingStatus,
  sendBulkEmail,
  sendEmail,
} from "@/services/email.service";
import type {
  BulkEmailJobStatusData,
  EmailSendData,
  EmailSendRequest,
  EmailSendingStatusData,
} from "@/types/email.types";

export function useEmailSending() {
  const [isSending, setIsSending] = useState(false);
  const [isCheckingStatus, setIsCheckingStatus] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [sendResult, setSendResult] = useState<EmailSendData | null>(null);
  const [bulkJob, setBulkJob] = useState<BulkEmailJobStatusData | null>(null);
  const [statusDetail, setStatusDetail] =
    useState<EmailSendingStatusData | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => stopPolling();
  }, [stopPolling]);

  const submitSend = useCallback(
    async (payload: EmailSendRequest): Promise<EmailSendData | null> => {
      if (isSending) return null;
      stopPolling();
      setIsSending(true);
      setSendError(null);
      setSendResult(null);
      setBulkJob(null);
      setStatusDetail(null);

      try {
        const res = await sendEmail(payload);
        setSendResult(res.data);
        return res.data;
      } catch (err) {
        const message =
          err instanceof Error
            ? err.message
            : "Unable to send email. Please check your account and try again.";
        setSendError(message);
        return null;
      } finally {
        setIsSending(false);
      }
    },
    [isSending, stopPolling]
  );

  const pollBulkProgress = useCallback(
    async (jobId: string) => {
      try {
        const res = await getBulkEmailStatus(jobId);
        const job = res.data;
        setBulkJob(job);
        if (job.status === "processing") {
          pollTimerRef.current = window.setTimeout(() => {
            void pollBulkProgress(jobId);
          }, 1500);
          return;
        }
        setIsSending(false);
        if (job.status === "failed" || job.status === "partially_failed") {
          setSendError(
            job.last_error ||
              `${job.recipients_failed} of ${job.total_recipients} recipients failed to send.`
          );
        }
      } catch (err) {
        setIsSending(false);
        setSendError(
          err instanceof Error
            ? err.message
            : "Unable to retrieve bulk sending progress."
        );
      }
    },
    []
  );

  const submitBulkSend = useCallback(
    async (
      payload: EmailSendRequest
    ): Promise<BulkEmailJobStatusData | null> => {
      if (isSending) return null;
      stopPolling();
      setIsSending(true);
      setSendError(null);
      setSendResult(null);
      setBulkJob(null);
      setStatusDetail(null);

      try {
        const res = await sendBulkEmail(payload);
        const job = res.data;
        setBulkJob(job);
        if (job.status === "processing") {
          pollTimerRef.current = window.setTimeout(() => {
            void pollBulkProgress(job.job_id);
          }, 1200);
        } else {
          setIsSending(false);
          if (job.status === "failed" || job.status === "partially_failed") {
            setSendError(
              job.last_error ||
                `${job.recipients_failed} of ${job.total_recipients} recipients failed to send.`
            );
          }
        }
        return job;
      } catch (err) {
        setIsSending(false);
        const message =
          err instanceof Error
            ? err.message
            : "Unable to start bulk email dispatch.";
        setSendError(message);
        return null;
      }
    },
    [isSending, pollBulkProgress, stopPolling]
  );

  const refreshStatus = useCallback(async (emailId: string) => {
    setIsCheckingStatus(true);
    try {
      const res = await getSendingStatus(emailId);
      setStatusDetail(res.data);
      return res.data;
    } catch (err) {
      setSendError(
        err instanceof Error ? err.message : "Unable to load sending status."
      );
      return null;
    } finally {
      setIsCheckingStatus(false);
    }
  }, []);

  const resetFeedback = useCallback(() => {
    stopPolling();
    setSendError(null);
    setSendResult(null);
    setBulkJob(null);
    setStatusDetail(null);
  }, [stopPolling]);

  const cancelScheduled = useCallback(async (emailId: string) => {
    setIsCheckingStatus(true);
    try {
      const res = await cancelScheduledEmail(emailId);
      setStatusDetail(res.data);
      return res.data;
    } catch (err) {
      setSendError(
        err instanceof Error ? err.message : "Unable to cancel scheduled email."
      );
      return null;
    } finally {
      setIsCheckingStatus(false);
    }
  }, []);

  return {
    isSending,
    isCheckingStatus,
    sendError,
    sendResult,
    bulkJob,
    statusDetail,
    submitSend,
    submitBulkSend,
    refreshStatus,
    cancelScheduled,
    resetFeedback,
  };
}
