export type HealthStatusValue = "ok" | "error";

export interface AppHealthResponse {
  status: HealthStatusValue;
  message: string;
}

export interface DatabaseHealthResponse {
  status: HealthStatusValue;
  database: string;
  connected: boolean;
  message: string;
}

export interface SystemHealthSnapshot {
  backend: AppHealthResponse | null;
  database: DatabaseHealthResponse | null;
  backendError: string | null;
  databaseError: string | null;
  isLoading: boolean;
  lastCheckedAt: string | null;
}
