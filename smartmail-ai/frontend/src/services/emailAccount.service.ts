import { apiRequest } from "@/services/api";
import type {
  EmailAccountActionResponse,
  EmailAccountListResponse,
  OAuthConnectResponse,
  SmtpConnectPayload,
  SmtpTestPayload,
  SmtpTestResponse,
} from "@/types/emailAccount";

export function getGmailConnectUrl(): Promise<OAuthConnectResponse> {
  return apiRequest<OAuthConnectResponse>("/email-accounts/gmail/connect", {
    method: "GET",
  });
}

export function getOutlookConnectUrl(): Promise<OAuthConnectResponse> {
  return apiRequest<OAuthConnectResponse>("/email-accounts/outlook/connect", {
    method: "GET",
  });
}

export function testSmtpConnection(
  payload: SmtpTestPayload
): Promise<SmtpTestResponse> {
  return apiRequest<SmtpTestResponse>("/email-accounts/smtp/test", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 15000,
  });
}

export function connectSmtpAccount(
  payload: SmtpConnectPayload
): Promise<EmailAccountActionResponse> {
  return apiRequest<EmailAccountActionResponse>("/email-accounts/smtp/connect", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 15000,
  });
}

export function listEmailAccounts(): Promise<EmailAccountListResponse> {
  return apiRequest<EmailAccountListResponse>("/email-accounts", {
    method: "GET",
  });
}

export function validateEmailAccount(
  accountId: string
): Promise<EmailAccountActionResponse> {
  return apiRequest<EmailAccountActionResponse>(
    `/email-accounts/${encodeURIComponent(accountId)}/validate`,
    { method: "POST", timeoutMs: 15000 }
  );
}

export function disconnectEmailAccount(
  accountId: string
): Promise<EmailAccountActionResponse> {
  return apiRequest<EmailAccountActionResponse>(
    `/email-accounts/${encodeURIComponent(accountId)}`,
    { method: "DELETE" }
  );
}

export function setDefaultEmailAccount(
  accountId: string
): Promise<EmailAccountActionResponse> {
  return apiRequest<EmailAccountActionResponse>(
    `/email-accounts/${encodeURIComponent(accountId)}/set-default`,
    { method: "POST" }
  );
}
