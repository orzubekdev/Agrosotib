export interface FinancialReport {
  date_from: string;
  date_to: string;
  gmv: number;
  revenue: number;
  commission: number;
  delivery_revenue: number;
  farmer_earnings: number;
  driver_earnings: number;
  refunds: number;
  payouts: number;
}

export type ReportType =
  | "orders"
  | "payments"
  | "transactions"
  | "payouts"
  | "deliveries"
  | "users"
  | "sales_report"
  | "delivery_report"
  | "driver_report"
  | "farmer_report"
  | "financial_report"
  | "region_report";
export type ExportFormat = "CSV" | "XLSX" | "PDF";
export type ExportStatus = "PENDING" | "PROCESSING" | "READY" | "FAILED";

export const REPORT_TYPE_LABELS: Record<ReportType, string> = {
  orders: "Buyurtmalar (raw)",
  payments: "To'lovlar (raw)",
  transactions: "Tranzaksiyalar (raw)",
  payouts: "Pul yechishlar (raw)",
  deliveries: "Yetkazishlar (raw)",
  users: "Foydalanuvchilar (raw)",
  sales_report: "Savdo hisoboti",
  delivery_report: "Yetkazish hisoboti",
  driver_report: "Haydovchilar hisoboti",
  farmer_report: "Fermerlar hisoboti",
  financial_report: "Moliyaviy hisobot",
  region_report: "Hudud hisoboti",
};

export type ReportFrequency = "DAILY" | "WEEKLY" | "MONTHLY";

export const REPORT_FREQUENCY_LABELS: Record<ReportFrequency, string> = {
  DAILY: "Har kuni",
  WEEKLY: "Har hafta",
  MONTHLY: "Har oy",
};

export interface ScheduledReport {
  id: string;
  report_type: string;
  format: ExportFormat;
  frequency: ReportFrequency;
  deliver_email: boolean;
  next_run_at: string;
  last_run_at: string | null;
  is_active: boolean;
  created_at: string;
}

export const EXPORT_STATUS_LABELS: Record<ExportStatus, string> = {
  PENDING: "Kutilmoqda",
  PROCESSING: "Jarayonda",
  READY: "Tayyor",
  FAILED: "Muvaffaqiyatsiz",
};

export interface ReportExportRead {
  id: string;
  report_type: string;
  format: ExportFormat;
  status: ExportStatus;
  file_url: string | null;
  error: string | null;
  created_at: string;
  completed_at: string | null;
}
