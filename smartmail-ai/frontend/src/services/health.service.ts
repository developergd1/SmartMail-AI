import { ApiError, apiRequest } from "@/services/api";
import type {
  AppHealthResponse,
  DatabaseHealthResponse,
} from "@/types/health";

export async function getApplicationHealth(): Promise<AppHealthResponse> {
  return apiRequest<AppHealthResponse>("/health", { method: "GET" });
}

export async function getDatabaseHealth(): Promise<DatabaseHealthResponse> {
  try {
    return await apiRequest<DatabaseHealthResponse>("/health/database", {
      method: "GET",
    });
  } catch (error) {
    if (
      error instanceof ApiError &&
      error.status === 503 &&
      typeof error.data === "object" &&
      error.data !== null &&
      "connected" in error.data
    ) {
      return error.data as DatabaseHealthResponse;
    }
    throw error;
  }
}
