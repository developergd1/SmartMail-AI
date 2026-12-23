import { apiRequest } from "@/services/api";
import type {
  ChangePasswordPayload,
  MessageResponse,
  UserProfile,
  UserProfileUpdatePayload,
} from "@/types/auth";

export function getMyProfile(): Promise<UserProfile> {
  return apiRequest<UserProfile>("/users/me", { method: "GET" });
}

export function updateMyProfile(
  payload: UserProfileUpdatePayload
): Promise<UserProfile> {
  return apiRequest<UserProfile>("/users/me", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function changeMyPassword(
  payload: ChangePasswordPayload
): Promise<MessageResponse> {
  return apiRequest<MessageResponse>("/users/me/change-password", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
