export type SupportTicketCategory =
  | "ORDER"
  | "DELIVERY"
  | "PAYMENT"
  | "REFUND"
  | "FARMER"
  | "DRIVER"
  | "PRODUCT"
  | "ACCOUNT"
  | "OTHER";

export type SupportTicketPriority = "LOW" | "NORMAL" | "HIGH" | "URGENT";
export type SupportTicketStatus =
  | "OPEN"
  | "IN_PROGRESS"
  | "WAITING_USER"
  | "RESOLVED"
  | "CLOSED";

export const SUPPORT_CATEGORY_LABELS: Record<SupportTicketCategory, string> = {
  ORDER: "Buyurtma",
  DELIVERY: "Yetkazib berish",
  PAYMENT: "To'lov",
  REFUND: "Qaytarish",
  FARMER: "Sotuvchi",
  DRIVER: "Haydovchi",
  PRODUCT: "Mahsulot",
  ACCOUNT: "Hisob",
  OTHER: "Boshqa",
};

export const SUPPORT_STATUS_LABELS: Record<SupportTicketStatus, string> = {
  OPEN: "Ochiq",
  IN_PROGRESS: "Ko'rib chiqilmoqda",
  WAITING_USER: "Javob kutilmoqda",
  RESOLVED: "Hal qilindi",
  CLOSED: "Yopilgan",
};

export interface SupportTicketRead {
  id: string;
  user_id: string;
  ticket_number: string;
  category: SupportTicketCategory;
  subject: string;
  description: string;
  priority: SupportTicketPriority;
  status: SupportTicketStatus;
  assigned_admin_id: string | null;
  conversation_id: string | null;
  sla_due_at: string | null;
  escalated_at: string | null;
  created_at: string;
  updated_at: string;
}
