export type AlertOperator = "GT" | "LT" | "GTE" | "LTE" | "EQ";
export type AlertSeverity = "INFO" | "WARNING" | "CRITICAL";

export const ALERT_OPERATOR_LABELS: Record<AlertOperator, string> = {
  GT: ">",
  LT: "<",
  GTE: ">=",
  LTE: "<=",
  EQ: "=",
};

export const ALERT_SEVERITY_LABELS: Record<AlertSeverity, string> = {
  INFO: "Info",
  WARNING: "Warning",
  CRITICAL: "Critical",
};

export interface AlertRule {
  id: string;
  metric: string;
  operator: AlertOperator;
  threshold: number;
  severity: AlertSeverity;
  enabled: boolean;
  created_at: string;
}

export interface AnalyticsAlert {
  id: string;
  rule_id: string;
  metric: string;
  value: number;
  threshold: number;
  severity: AlertSeverity;
  message: string;
  acknowledged_at: string | null;
  created_at: string;
}

export const ALERT_METRICS = [
  "no_driver_rate",
  "payment_failure_rate",
  "cancellation_rate",
  "revenue_change_percent",
  "delivery_time_change_percent",
] as const;
