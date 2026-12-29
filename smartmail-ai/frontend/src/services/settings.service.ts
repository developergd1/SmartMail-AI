import { apiRequest } from "@/services/api";
import type { MessageResponse } from "@/types/auth";
import type {
  AccountDeletePayload,
  WorkspaceProfile,
  WorkspaceProfileUpdatePayload,
} from "@/types/settings.types";

export function getMyWorkspace(): Promise<WorkspaceProfile> {
  return apiRequest<WorkspaceProfile>("/workspace", { method: "GET" });
}

export function updateMyWorkspace(
  payload: WorkspaceProfileUpdatePayload
): Promise<WorkspaceProfile> {
  return apiRequest<WorkspaceProfile>("/workspace", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function revokeAllMySessions(): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/users/me/logout-all", {
    method: "POST",
  });
}

export function deleteMyAccount(
  payload: AccountDeletePayload
): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/users/me/delete-account", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
