export type SupportTicketStatus =
  | "OPEN"
  | "IN_PROGRESS"
  | "WAITING_USER"
  | "RESOLVED"
  | "CLOSED";
export type SupportTicketPriority = "LOW" | "NORMAL" | "HIGH" | "URGENT";
export type SupportTicketCategory =
  | "PAYMENT"
  | "ORDER"
  | "DELIVERY"
  | "PRODUCT"
  | "ACCOUNT"
  | "DRIVER"
  | "FARMER"
  | "OTHER";

export const TICKET_STATUS_LABELS: Record<SupportTicketStatus, string> = {
  OPEN: "Ochiq",
  IN_PROGRESS: "Jarayonda",
  WAITING_USER: "Foydalanuvchini kutmoqda",
  RESOLVED: "Hal qilindi",
  CLOSED: "Yopildi",
};

export const TICKET_PRIORITY_LABELS: Record<SupportTicketPriority, string> = {
  LOW: "Past",
  NORMAL: "O'rtacha",
  HIGH: "Yuqori",
  URGENT: "Shoshilinch",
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

// Phase 14 — support messaging now flows through the unified `messages`
// table (a `type=SUPPORT` conversation), same shape the buyer/farmer/
// driver chat uses. `sender_type` doesn't exist any more; the admin UI
// distinguishes "mine" by comparing `sender_id` against `ticket.user_id`
// (anyone who isn't the ticket's own filer is an admin, for rendering
// purposes only — not a security check).
export interface SupportTicketMessageRead {
  id: string;
  sender_id: string;
  message_type: "TEXT" | "IMAGE" | "FILE" | "LOCATION" | "SYSTEM";
  content: string;
  created_at: string;
}

export interface SupportTicketDetail extends SupportTicketRead {
  messages: SupportTicketMessageRead[];
}

export interface SupportTicketNoteRead {
  id: string;
  admin_id: string | null;
  note: string;
  created_at: string;
}
