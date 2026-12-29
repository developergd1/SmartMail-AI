import {
  API_BASE_URL,
  ApiError,
  apiRequest,
  getActiveAccessToken,
  tryRefreshAccessToken,
} from "@/services/api";
import type {
  AiAssistantActionResponse,
  AiConversationDetail,
  AiConversationSummary,
  AiGeneratePayload,
  AiLanguagePayload,
  AiRecipientExtractData,
  AiRewritePayload,
  AiTonePayload,
} from "@/types/aiAssistant.types";

export function generateAiEmail(
  payload: AiGeneratePayload
): Promise<AiAssistantActionResponse> {
  return apiRequest<AiAssistantActionResponse>("/ai-assistant/generate", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 125000,
  });
}

export async function generateAiEmailStream(
  payload: AiGeneratePayload,
  callbacks: {
    onDelta?: (delta: { subject: string; body: string }) => void;
  } = {},
  _retried = false
): Promise<AiAssistantActionResponse> {
  const token = getActiveAccessToken();
  const controller = new AbortController();
  const inactivityTimeoutMs = 130000;
  let timerId = window.setTimeout(() => controller.abort(), inactivityTimeoutMs);

  const resetTimer = () => {
    window.clearTimeout(timerId);
    timerId = window.setTimeout(() => controller.abort(), inactivityTimeoutMs);
  };

  try {
    const response = await fetch(
      `${API_BASE_URL}/ai-assistant/generate/stream`,
      {
        method: "POST",
        credentials: "include",
        signal: controller.signal,
        headers: {
          Accept: "text/event-stream, application/json",
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify(payload),
      }
    );

    if (response.status === 401 && !_retried) {
      const refreshed = await tryRefreshAccessToken();
      if (refreshed) {
        window.clearTimeout(timerId);
        return await generateAiEmailStream(payload, callbacks, true);
      }
    }

    if (response.status === 404) {
      window.clearTimeout(timerId);
      return await generateAiEmail(payload);
    }

    const contentType = response.headers.get("content-type") ?? "";
    if (!response.ok) {
      const errBody = contentType.includes("application/json")
        ? await response.json().catch(() => null)
        : null;
      throw new ApiError(
        errBody?.detail ||
          errBody?.message ||
          `Request failed with status ${response.status}`,
        response.status,
        errBody
      );
    }

    if (contentType.includes("application/json") || !response.body) {
      const jsonRes = (await response.json()) as AiAssistantActionResponse;
      if (jsonRes?.data) {
        callbacks.onDelta?.({
          subject: jsonRes.data.subject,
          body: jsonRes.data.body,
        });
      }
      return jsonRes;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let finalResponse: AiAssistantActionResponse | null = null;

    const processEventBlock = (block: string) => {
      const lines = block.split(/\r?\n/);
      let eventName = "message";
      const dataLines: string[] = [];

      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trimStart());
        }
      }

      if (dataLines.length === 0) return;
      const rawJson = dataLines.join("\n");
      let parsed: Record<string, unknown>;
      try {
        parsed = JSON.parse(rawJson) as Record<string, unknown>;
      } catch {
        return;
      }

      if (eventName === "delta") {
        callbacks.onDelta?.({
          subject: String(parsed.subject ?? ""),
          body: String(parsed.body ?? ""),
        });
      } else if (eventName === "error") {
        throw new ApiError(
          String(parsed.detail ?? "AI email generation failed."),
          400,
          parsed
        );
      } else if (eventName === "done") {
        finalResponse = parsed as unknown as AiAssistantActionResponse;
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      resetTimer();
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() ?? "";
      for (const part of parts) {
        if (part.trim()) {
          processEventBlock(part);
        }
      }
    }

    if (buffer.trim()) {
      processEventBlock(buffer);
    }

    if (!finalResponse) {
      throw new ApiError("AI stream ended before completing email draft.", 502);
    }
    return finalResponse;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("AI streaming timed out waiting for model response.", 408);
    }
    throw new ApiError(
      error instanceof Error ? error.message : "AI streaming failed.",
      0
    );
  } finally {
    window.clearTimeout(timerId);
  }
}

export function rewriteAiEmail(
  payload: AiRewritePayload
): Promise<AiAssistantActionResponse> {
  return apiRequest<AiAssistantActionResponse>("/ai-assistant/rewrite", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 125000,
  });
}

export function convertAiEmailTone(
  payload: AiTonePayload
): Promise<AiAssistantActionResponse> {
  return apiRequest<AiAssistantActionResponse>("/ai-assistant/tone", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 125000,
  });
}

export function convertAiEmailLanguage(
  payload: AiLanguagePayload
): Promise<AiAssistantActionResponse> {
  return apiRequest<AiAssistantActionResponse>("/ai-assistant/language", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 125000,
  });
}

export function listAiConversations(limit = 20): Promise<{
  success: boolean;
  data: AiConversationSummary[];
}> {
  return apiRequest(
    `/ai-assistant/conversations?limit=${encodeURIComponent(String(limit))}`,
    {
      method: "GET",
    }
  );
}

export function getAiConversation(conversationId: string): Promise<{
  success: boolean;
  data: AiConversationDetail;
}> {
  return apiRequest(
    `/ai-assistant/conversations/${encodeURIComponent(conversationId)}`,
    {
      method: "GET",
    }
  );
}

export function deleteAiConversation(
  conversationId: string
): Promise<{ success: boolean; message: string }> {
  return apiRequest(
    `/ai-assistant/conversations/${encodeURIComponent(conversationId)}`,
    {
      method: "DELETE",
    }
  );
}

export async function extractRecipientsFromFile(
  file: File,
  _retried = false
): Promise<{
  success: boolean;
  message: string;
  data: AiRecipientExtractData;
}> {
  const token = getActiveAccessToken();
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(
    `${API_BASE_URL}/ai-assistant/recipients/extract`,
    {
      method: "POST",
      credentials: "include",
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      body: formData,
    }
  );

  if (response.status === 401 && !_retried) {
    const refreshed = await tryRefreshAccessToken();
    if (refreshed) {
      return extractRecipientsFromFile(file, true);
    }
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(
      payload?.message || payload?.detail || `Upload failed (${response.status})`,
      response.status,
      payload
    );
  }
  return payload as {
    success: boolean;
    message: string;
    data: AiRecipientExtractData;
  };
}
