export type ComplaintCategory =
  | "LATE"
  | "RUDE_BEHAVIOR"
  | "DAMAGE"
  | "WRONG_DELIVERY"
  | "OTHER";

export type ComplaintStatus = "OPEN" | "IN_REVIEW" | "RESOLVED" | "REJECTED";

export const COMPLAINT_CATEGORY_LABELS: Record<ComplaintCategory, string> = {
  LATE: "Kech qoldi",
  RUDE_BEHAVIOR: "Qo'pol muomala",
  DAMAGE: "Mahsulot shikastlangan",
  WRONG_DELIVERY: "Noto'g'ri yetkazib berildi",
  OTHER: "Boshqa sabab",
};

export const COMPLAINT_STATUS_LABELS: Record<ComplaintStatus, string> = {
  OPEN: "Ko'rib chiqilmoqda",
  IN_REVIEW: "Tekshirilmoqda",
  RESOLVED: "Hal qilindi",
  REJECTED: "Rad etildi",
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
