export type ConversationType =
  | "BUYER_FARMER"
  | "BUYER_DRIVER"
  | "FARMER_DRIVER"
  | "SUPPORT";
export type ConversationStatus = "ACTIVE" | "READ_ONLY" | "CLOSED";
export type MessageType = "TEXT" | "IMAGE" | "FILE" | "LOCATION" | "SYSTEM";
export type MessageStatus = "SENT" | "DELIVERED" | "READ";
export type MessageReportReason =
  | "SPAM"
  | "HARASSMENT"
  | "FRAUD"
  | "INAPPROPRIATE"
  | "OTHER";

export const MESSAGE_REPORT_REASON_LABELS: Record<MessageReportReason, string> =
  {
    SPAM: "Spam",
    HARASSMENT: "Tahdid/haqorat",
    FRAUD: "Firibgarlik",
    INAPPROPRIATE: "Nomaqbul kontent",
    OTHER: "Boshqa sabab",
  };

export interface ConversationRead {
  id: string;
  type: ConversationType;
  order_id: string | null;
  delivery_id: string | null;
  status: ConversationStatus;
  created_at: string;
  updated_at: string;
}

export interface MessageAttachmentRead {
  id: string;
  content_type: string;
  file_size: number;
  url: string;
}

export interface MessageRead {
  id: string;
  conversation_id: string;
  sender_id: string;
  message_type: MessageType;
  content: string;
  reply_to_id: string | null;
  created_at: string;
  edited_at: string | null;
  deleted_at: string | null;
  status: MessageStatus;
  attachments: MessageAttachmentRead[];
}

export interface CursorPage {
  items: MessageRead[];
  next_cursor: string | null;
}

export interface ConversationSummary {
  conversation: ConversationRead;
  last_message: MessageRead | null;
  unread_count: number;
}
