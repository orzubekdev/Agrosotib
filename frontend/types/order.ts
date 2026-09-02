import type { Address } from "./address";
import type { ProductUnit } from "./product";

export type DeliveryMethod = "PICKUP" | "FARMER_DELIVERY" | "AGROSOTIB_DRIVER";

export type OrderStatus =
  | "PENDING"
  | "CONFIRMED"
  | "FARMER_ACCEPTED"
  | "PREPARING"
  | "READY_FOR_PICKUP"
  | "DRIVER_SEARCHING"
  | "DRIVER_ASSIGNED"
  | "DRIVER_ARRIVED"
  | "PICKED_UP"
  | "IN_TRANSIT"
  | "DELIVERED"
  | "CANCELLED"
  | "COMPLETED";

export type OrderGroupStatus =
  | "PENDING"
  | "PROCESSING"
  | "COMPLETED"
  | "PARTIALLY_COMPLETED"
  | "CANCELLED";

export type CancellationReason =
  | "CUSTOMER_CHANGED_MIND"
  | "FARMER_REQUEST"
  | "PRODUCT_UNAVAILABLE"
  | "DELIVERY_PROBLEM"
  | "PAYMENT_FAILED"
  | "TOO_LARGE"
  | "FARMER_BUSY"
  | "PRICE_ERROR"
  | "OTHER";

export type PaymentStatus =
  | "PENDING"
  | "PROCESSING"
  | "PAID"
  | "FAILED"
  | "CANCELLED"
  | "REFUND_PENDING"
  | "REFUNDED"
  | "PARTIALLY_REFUNDED";

export const DELIVERY_METHOD_LABELS: Record<DeliveryMethod, string> = {
  PICKUP: "Olib ketish",
  FARMER_DELIVERY: "Sotuvchi yetkazib beradi",
  AGROSOTIB_DRIVER: "Kuryer orqali",
};

export const ORDER_STATUS_LABELS: Record<OrderStatus, string> = {
  PENDING: "Kutilmoqda",
  CONFIRMED: "Tasdiqlangan",
  FARMER_ACCEPTED: "Sotuvchi qabul qildi",
  PREPARING: "Tayyorlanmoqda",
  READY_FOR_PICKUP: "Tayyor",
  DRIVER_SEARCHING: "Haydovchi qidirilmoqda",
  DRIVER_ASSIGNED: "Haydovchi tayinlandi",
  DRIVER_ARRIVED: "Haydovchi yetib keldi",
  PICKED_UP: "Yuk olindi",
  IN_TRANSIT: "Yo'lda",
  DELIVERED: "Yetkazildi",
  CANCELLED: "Bekor qilindi",
  COMPLETED: "Yakunlandi",
};

export const ORDER_GROUP_STATUS_LABELS: Record<OrderGroupStatus, string> = {
  PENDING: "Kutilmoqda",
  PROCESSING: "Jarayonda",
  COMPLETED: "Yakunlandi",
  PARTIALLY_COMPLETED: "Qisman yakunlandi",
  CANCELLED: "Bekor qilindi",
};

export const CANCELLATION_REASON_LABELS: Record<CancellationReason, string> = {
  CUSTOMER_CHANGED_MIND: "Fikrim o'zgardi",
  FARMER_REQUEST: "Sotuvchi so'rovi",
  PRODUCT_UNAVAILABLE: "Mahsulot mavjud emas",
  DELIVERY_PROBLEM: "Yetkazib berish muammosi",
  PAYMENT_FAILED: "To'lov muvaffaqiyatsiz bo'ldi",
  TOO_LARGE: "Buyurtma hajmi juda katta",
  FARMER_BUSY: "Sotuvchi band",
  PRICE_ERROR: "Narxda xatolik",
  OTHER: "Boshqa sabab",
};

export const BUYER_CANCELLATION_REASONS: CancellationReason[] = [
  "CUSTOMER_CHANGED_MIND",
  "FARMER_REQUEST",
  "PRODUCT_UNAVAILABLE",
  "DELIVERY_PROBLEM",
  "PAYMENT_FAILED",
  "OTHER",
];

export const FARMER_REJECTION_REASONS: CancellationReason[] = [
  "PRODUCT_UNAVAILABLE",
  "TOO_LARGE",
  "FARMER_BUSY",
  "PRICE_ERROR",
  "OTHER",
];

export const PAYMENT_STATUS_LABELS: Record<PaymentStatus, string> = {
  PENDING: "Kutilmoqda",
  PROCESSING: "Jarayonda",
  PAID: "To'langan",
  FAILED: "Muvaffaqiyatsiz",
  CANCELLED: "Bekor qilindi",
  REFUND_PENDING: "Qaytarish ko'rib chiqilmoqda",
  REFUNDED: "To'liq qaytarilgan",
  PARTIALLY_REFUNDED: "Qisman qaytarilgan",
};

export interface OrderItemRead {
  id: string;
  product_id: string | null;
  product_name_snapshot: string;
  unit_price: number;
  quantity: number;
  unit: ProductUnit;
  total_price: number;
}

export interface OrderStatusHistoryRead {
  old_status: OrderStatus | null;
  new_status: OrderStatus;
  note: string | null;
  created_at: string;
}

export interface OrderFarmerSummary {
  id: string;
  business_name: string;
  rating: number;
  verification_status: "PENDING" | "APPROVED" | "REJECTED";
}

export interface OrderBuyerSummary {
  id: string;
  company_name: string;
}

export interface BuyerOrderRead {
  id: string;
  order_group_id: string;
  order_number: string;
  status: OrderStatus;
  farmer: OrderFarmerSummary;
  items: OrderItemRead[];
  subtotal: number;
  delivery_fee: number;
  platform_fee: number;
  total_amount: number;
  currency: string;
  delivery_method: DeliveryMethod;
  pickup_address: Address;
  delivery_address: Address | null;
  buyer_note: string | null;
  cancellation_reason: CancellationReason | null;
  status_history: OrderStatusHistoryRead[];
  created_at: string;
  confirmed_at: string | null;
  cancelled_at: string | null;
  completed_at: string | null;
}

export interface BuyerOrderListItem {
  id: string;
  order_group_id: string;
  order_number: string;
  status: OrderStatus;
  farmer: OrderFarmerSummary;
  items_count: number;
  total_amount: number;
  currency: string;
  delivery_method: DeliveryMethod;
  created_at: string;
}

export interface FarmerOrderRead {
  id: string;
  order_group_id: string;
  order_number: string;
  status: OrderStatus;
  buyer: OrderBuyerSummary;
  items: OrderItemRead[];
  subtotal: number;
  delivery_fee: number;
  platform_fee: number;
  total_amount: number;
  currency: string;
  delivery_method: DeliveryMethod;
  delivery_address: Address | null;
  buyer_note: string | null;
  farmer_note: string | null;
  cancellation_reason: CancellationReason | null;
  status_history: OrderStatusHistoryRead[];
  created_at: string;
  confirmed_at: string | null;
  cancelled_at: string | null;
  completed_at: string | null;
}

export interface FarmerOrderListItem {
  id: string;
  order_group_id: string;
  order_number: string;
  status: OrderStatus;
  buyer: OrderBuyerSummary;
  items_count: number;
  total_amount: number;
  currency: string;
  delivery_method: DeliveryMethod;
  created_at: string;
}

export interface OrderGroupOrderSummary {
  id: string;
  order_number: string;
  farmer: OrderFarmerSummary;
  status: OrderStatus;
  total_amount: number;
}

export interface OrderGroupRead {
  id: string;
  group_number: string;
  status: OrderGroupStatus;
  subtotal: number;
  delivery_fee: number;
  platform_fee: number;
  total_amount: number;
  currency: string;
  orders: OrderGroupOrderSummary[];
  created_at: string;
  updated_at: string;
}

export type PaymentMethod =
  | "MOCK"
  | "CARD"
  | "BANK_CARD"
  | "ONLINE"
  | "CASH"
  | "OTHER";

export interface PaymentRead {
  id: string;
  order_id: string;
  order_group_id: string | null;
  amount: number;
  currency: string;
  provider: "MOCK" | "OTHER";
  payment_method: PaymentMethod;
  provider_transaction_id: string | null;
  status: PaymentStatus;
  refunded_amount: number;
  paid_at: string | null;
  failed_at: string | null;
  created_at: string;
}
