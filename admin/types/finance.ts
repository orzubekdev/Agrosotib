export type PaymentStatus =
  | "PENDING"
  | "PROCESSING"
  | "PAID"
  | "FAILED"
  | "CANCELLED"
  | "REFUND_PENDING"
  | "REFUNDED"
  | "PARTIALLY_REFUNDED";

export const PAYMENT_STATUS_LABELS: Record<PaymentStatus, string> = {
  PENDING: "Kutilmoqda",
  PROCESSING: "Jarayonda",
  PAID: "To'langan",
  FAILED: "Muvaffaqiyatsiz",
  CANCELLED: "Bekor qilindi",
  REFUND_PENDING: "Qaytarish kutilmoqda",
  REFUNDED: "To'liq qaytarilgan",
  PARTIALLY_REFUNDED: "Qisman qaytarilgan",
};

export interface PaymentRead {
  id: string;
  order_id: string;
  order_group_id: string | null;
  amount: number;
  currency: string;
  provider: string;
  payment_method: string;
  provider_transaction_id: string | null;
  status: PaymentStatus;
  refunded_amount: number;
  paid_at: string | null;
  failed_at: string | null;
  created_at: string;
}

export type RefundStatus =
  | "REFUND_PENDING"
  | "APPROVED"
  | "REJECTED"
  | "PROCESSING"
  | "REFUNDED"
  | "FAILED";

export const REFUND_STATUS_LABELS: Record<RefundStatus, string> = {
  REFUND_PENDING: "Ko'rib chiqilmoqda",
  APPROVED: "Tasdiqlandi",
  REJECTED: "Rad etildi",
  PROCESSING: "Qayta ishlanmoqda",
  REFUNDED: "Qaytarildi",
  FAILED: "Muvaffaqiyatsiz",
};

export interface RefundRead {
  id: string;
  order_id: string;
  payment_id: string;
  order_item_id: string | null;
  type: "FULL_REFUND" | "PARTIAL_REFUND";
  reason: string;
  amount: number;
  currency: string;
  status: RefundStatus;
  admin_note: string | null;
  reviewed_at: string | null;
  refunded_at: string | null;
  created_at: string;
}

export type PayoutStatus =
  | "PENDING"
  | "PROCESSING"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export const PAYOUT_STATUS_LABELS: Record<PayoutStatus, string> = {
  PENDING: "Kutilmoqda",
  PROCESSING: "Jarayonda",
  COMPLETED: "Yakunlandi",
  FAILED: "Muvaffaqiyatsiz",
  CANCELLED: "Bekor qilindi",
};

export interface PayoutRead {
  id: string;
  owner_type: "FARMER" | "DRIVER";
  amount: number;
  currency: string;
  destination: string;
  status: PayoutStatus;
  failed_reason: string | null;
  processed_at: string | null;
  created_at: string;
}
