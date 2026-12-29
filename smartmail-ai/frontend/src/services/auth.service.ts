import { apiRequest } from "@/services/api";
import type {
  AuthResponse,
  ForgotPasswordPayload,
  LoginPayload,
  MessageResponse,
  RegisterPayload,
  ResetPasswordPayload,
} from "@/types/auth";

export function registerAccount(payload: RegisterPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuth: true,
    timeoutMs: 25000,
  });
}

export function loginUser(payload: LoginPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuth: true,
    timeoutMs: 25000,
  });
}

export function refreshAuthSession(): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/refresh", {
    method: "POST",
    skipAuth: true,
    timeoutMs: 25000,
  });
}

export function logoutUser(): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/auth/logout", {
    method: "POST",
    skipAuth: true,
  });
}

export function getCurrentMe(): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/me", { method: "GET" });
}

export function requestAdminApproval(): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/request-approval", {
    method: "POST",
  });
}

export function requestPasswordReset(
  payload: ForgotPasswordPayload
): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuth: true,
  });
}

export function resetPassword(
  payload: ResetPasswordPayload
): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/auth/reset-password", {
    method: "POST",
    body: JSON.stringify(payload),
    skipAuth: true,
  });
}
