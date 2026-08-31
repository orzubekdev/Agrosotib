export type AnnouncementTarget = "BUYERS" | "FARMERS" | "DRIVERS" | "ALL";

export const ANNOUNCEMENT_TARGET_LABELS: Record<AnnouncementTarget, string> = {
  BUYERS: "Buyers",
  FARMERS: "Farmers",
  DRIVERS: "Drivers",
  ALL: "All",
};

export interface AnnouncementRead {
  id: string;
  title: string;
  body: string;
  target: AnnouncementTarget;
  scheduled_at: string | null;
  expires_at: string | null;
  sent_at: string | null;
  created_by_admin_id: string | null;
  created_at: string;
}

export type ConversationType =
  | "BUYER_FARMER"
  | "BUYER_DRIVER"
  | "FARMER_DRIVER"
  | "SUPPORT";

export interface ConversationRead {
  id: string;
  type: ConversationType;
  order_id: string | null;
  delivery_id: string | null;
  status: "ACTIVE" | "READ_ONLY" | "CLOSED";
  created_at: string;
  updated_at: string;
}

export type MessageReportReason =
  | "SPAM"
  | "HARASSMENT"
  | "FRAUD"
  | "INAPPROPRIATE"
  | "OTHER";

export interface MessageReportRead {
  id: string;
  message_id: string;
  reporter_id: string;
  reason: MessageReportReason;
  note: string | null;
  created_at: string;
}
