export type ComplaintCategory =
  | "LATE"
  | "RUDE_BEHAVIOR"
  | "DAMAGE"
  | "WRONG_DELIVERY"
  | "OTHER";

export type ComplaintStatus = "OPEN" | "IN_REVIEW" | "RESOLVED" | "REJECTED";

export const COMPLAINT_CATEGORY_LABELS: Record<ComplaintCategory, string> = {
  LATE: "Late",
  RUDE_BEHAVIOR: "Rude behavior",
  DAMAGE: "Damage",
  WRONG_DELIVERY: "Wrong delivery",
  OTHER: "Other",
};

export const COMPLAINT_STATUS_LABELS: Record<ComplaintStatus, string> = {
  OPEN: "Open",
  IN_REVIEW: "In review",
  RESOLVED: "Resolved",
  REJECTED: "Rejected",
};

export interface ComplaintRead {
  id: string;
  order_id: string;
  created_by_user_id: string;
  against_user_id: string | null;
  category: ComplaintCategory | null;
  reason: string;
  description: string | null;
  status: ComplaintStatus;
  admin_note: string | null;
  created_at: string;
  updated_at: string;
}
