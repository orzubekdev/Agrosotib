export type WalletOwnerType = "FARMER" | "DRIVER" | "PLATFORM";
export type WalletBalanceField = "AVAILABLE" | "PENDING";

export type PayoutStatus =
  | "PENDING"
  | "PROCESSING"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export type RefundType = "FULL_REFUND" | "PARTIAL_REFUND";

export type RefundReason =
  | "PRODUCT_UNAVAILABLE"
  | "DAMAGED_PRODUCT"
  | "WRONG_PRODUCT"
  | "DELIVERY_FAILURE"
  | "BUYER_REQUEST"
  | "FARMER_REQUEST"
  | "ADMIN_ADJUSTMENT"
  | "OTHER";

export type RefundStatus =
  | "REFUND_PENDING"
  | "APPROVED"
  | "REJECTED"
  | "PROCESSING"
  | "REFUNDED"
  | "FAILED";

export const PAYOUT_STATUS_LABELS: Record<PayoutStatus, string> = {
  PENDING: "Kutilmoqda",
  PROCESSING: "Jarayonda",
  COMPLETED: "Yakunlandi",
  FAILED: "Muvaffaqiyatsiz",
  CANCELLED: "Bekor qilindi",
};

export const REFUND_STATUS_LABELS: Record<RefundStatus, string> = {
  REFUND_PENDING: "Ko'rib chiqilmoqda",
  APPROVED: "Tasdiqlandi",
  REJECTED: "Rad etildi",
  PROCESSING: "Qayta ishlanmoqda",
  REFUNDED: "Qaytarildi",
  FAILED: "Muvaffaqiyatsiz",
};

export const REFUND_REASON_LABELS: Record<RefundReason, string> = {
  PRODUCT_UNAVAILABLE: "Mahsulot mavjud emas",
  DAMAGED_PRODUCT: "Mahsulot shikastlangan",
  WRONG_PRODUCT: "Noto'g'ri mahsulot",
  DELIVERY_FAILURE: "Yetkazib berish muammosi",
  BUYER_REQUEST: "Xaridor so'rovi",
  FARMER_REQUEST: "Sotuvchi so'rovi",
  ADMIN_ADJUSTMENT: "Admin tuzatishi",
  OTHER: "Boshqa sabab",
};

export interface WalletRead {
  id: string;
  owner_type: WalletOwnerType;
  currency: string;
  available_balance: number;
  pending_balance: number;
  updated_at: string;
}

export interface WalletTransactionRead {
  id: string;
  balance_field: WalletBalanceField;
  amount: number;
  balance_before: number;
  balance_after: number;
  description: string | null;
  created_at: string;
}

export interface PayoutRead {
  id: string;
  owner_type: WalletOwnerType;
  amount: number;
  currency: string;
  destination: string;
  status: PayoutStatus;
  failed_reason: string | null;
  processed_at: string | null;
  created_at: string;
}

export interface RefundRead {
  id: string;
  order_id: string;
  payment_id: string;
  order_item_id: string | null;
  type: RefundType;
  reason: RefundReason;
  amount: number;
  currency: string;
  status: RefundStatus;
  admin_note: string | null;
  reviewed_at: string | null;
  refunded_at: string | null;
  created_at: string;
}

export interface FinancialTransactionRead {
  id: string;
  transaction_number: string;
  type: string;
  reference_type: string;
  reference_id: string;
  from_account: string;
  to_account: string;
  amount: number;
  currency: string;
  status: string;
  created_at: string;
}
