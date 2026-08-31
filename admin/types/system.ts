export interface ComponentHealth {
  name: string;
  status: "ok" | "degraded" | "down";
  detail: string | null;
}

export interface SystemHealth {
  components: ComponentHealth[];
  websocket_connections: number;
  failed_jobs: number;
  failed_events: number;
}

export type BackgroundJobStatus = "PENDING" | "RUNNING" | "SUCCESS" | "FAILED";

export const JOB_STATUS_LABELS: Record<BackgroundJobStatus, string> = {
  PENDING: "Kutilmoqda",
  RUNNING: "Ishlamoqda",
  SUCCESS: "Muvaffaqiyatli",
  FAILED: "Muvaffaqiyatsiz",
};

export interface BackgroundJobRead {
  id: string;
  job_name: string;
  status: BackgroundJobStatus;
  attempts: number;
  error: string | null;
  created_at: string;
  last_retry_at: string | null;
  finished_at: string | null;
}
