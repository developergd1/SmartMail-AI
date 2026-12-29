const DEFAULT_API_BASE_URL = "http://localhost:8000/api/v1";

function resolveApiBaseUrl(): string {
  const configured = (import.meta.env.VITE_API_BASE_URL || "").trim();
  const isLocalTarget =
    !configured ||
    /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(configured);

  if (typeof window !== "undefined") {
    const isBrowserLocal =
      window.location.hostname === "localhost" ||
      window.location.hostname === "127.0.0.1";
    const isViteDevOrPreview =
      window.location.port === "5173" || window.location.port === "4173";

    if (isLocalTarget && (!isBrowserLocal || isViteDevOrPreview)) {
      return "/api/v1";
    }
  }

  return (configured || DEFAULT_API_BASE_URL).replace(/\/+$/, "");
}

export const API_BASE_URL = resolveApiBaseUrl();

export class ApiError extends Error {
  public readonly status: number;
  public readonly data: unknown;

  constructor(message: string, status: number, data?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

interface AuthInterceptorHooks {
  getAccessToken: () => string | null;
  refreshSession: () => Promise<string | null>;
  onAuthFailure: () => void;
}

let authHooks: AuthInterceptorHooks | null = null;
let pendingRefreshPromise: Promise<string | null> | null = null;

export function registerAuthHooks(hooks: AuthInterceptorHooks): void {
  authHooks = hooks;
}

export function getActiveAccessToken(): string | null {
  return authHooks ? authHooks.getAccessToken() : null;
}

export async function tryRefreshAccessToken(): Promise<string | null> {
  if (!authHooks) return null;
  if (!pendingRefreshPromise) {
    pendingRefreshPromise = authHooks.refreshSession().finally(() => {
      pendingRefreshPromise = null;
    });
  }
  try {
    const refreshed = await pendingRefreshPromise;
    if (!refreshed) {
      authHooks.onAuthFailure();
    }
    return refreshed;
  } catch (err) {
    if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
      authHooks.onAuthFailure();
    }
    return null;
  }
}

function extractErrorMessage(payload: unknown, status: number): string {
  if (typeof payload === "object" && payload !== null) {
    const obj = payload as Record<string, unknown>;
    if (typeof obj.message === "string") {
      return obj.message;
    }
    if (typeof obj.detail === "string") {
      return obj.detail;
    }
    if (Array.isArray(obj.detail) && obj.detail.length > 0) {
      const first = obj.detail[0] as { msg?: unknown };
      if (typeof first?.msg === "string") {
        return first.msg.replace(/^Value error,\s*/i, "");
      }
    }
  }
  return `Request failed with status ${status}`;
}

interface RequestOptions extends RequestInit {
  timeoutMs?: number;
  skipAuth?: boolean;
  _retried?: boolean;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const {
    timeoutMs = 20000,
    headers,
    skipAuth = false,
    _retried = false,
    ...fetchOptions
  } = options;
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);

  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${API_BASE_URL}${normalizedPath}`;

  const token = !skipAuth && authHooks ? authHooks.getAccessToken() : null;
  const requestHeaders: Record<string, string> = {
    Accept: "application/json",
    "Content-Type": "application/json",
    ...(headers as Record<string, string> | undefined),
  };

  if (token && !requestHeaders.Authorization) {
    requestHeaders.Authorization = `Bearer ${token}`;
  }

  try {
    const response = await fetch(url, {
      ...fetchOptions,
      credentials: "include",
      signal: controller.signal,
      headers: requestHeaders,
    });

    const contentType = response.headers.get("content-type") ?? "";
    const isJson = contentType.includes("application/json");
    const payload = isJson ? await response.json() : await response.text();

    const isAuthEndpoint =
      normalizedPath === "/auth/login" ||
      normalizedPath === "/auth/register" ||
      normalizedPath === "/auth/refresh" ||
      normalizedPath === "/auth/logout";

    if (
      response.status === 401 &&
      !skipAuth &&
      !_retried &&
      !isAuthEndpoint &&
      authHooks
    ) {
      if (!pendingRefreshPromise) {
        pendingRefreshPromise = authHooks
          .refreshSession()
          .finally(() => {
            pendingRefreshPromise = null;
          });
      }

      try {
        const refreshedToken = await pendingRefreshPromise;
        if (refreshedToken) {
          return apiRequest<T>(path, {
            ...options,
            _retried: true,
            headers: {
              ...(headers as Record<string, string> | undefined),
              Authorization: `Bearer ${refreshedToken}`,
            },
          });
        }
        authHooks.onAuthFailure();
      } catch (refreshError) {
        if (
          refreshError instanceof ApiError &&
          (refreshError.status === 401 || refreshError.status === 403)
        ) {
          authHooks.onAuthFailure();
        }
        throw refreshError;
      }
    }

    if (!response.ok) {
      throw new ApiError(
        extractErrorMessage(payload, response.status),
        response.status,
        payload
      );
    }

    return payload as T;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("API request timed out", 408);
    }
    const message =
      error instanceof Error &&
      error.message.toLowerCase().includes("failed to fetch")
        ? `Unable to reach SmartMail AI backend (${API_BASE_URL}). Verify the FastAPI server is running.`
        : error instanceof Error
          ? error.message
          : "Unable to reach SmartMail AI backend";
    throw new ApiError(message, 0);
  } finally {
    window.clearTimeout(timeoutId);
  }
}
