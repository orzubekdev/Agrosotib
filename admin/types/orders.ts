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

export const ORDER_STATUS_LABELS: Record<OrderStatus, string> = {
  PENDING: "Kutilmoqda",
  CONFIRMED: "Tasdiqlangan",
  FARMER_ACCEPTED: "Fermer qabul qildi",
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

export interface AdminOrderListItem {
  id: string;
  order_group_id: string;
  order_number: string;
  status: OrderStatus;
  buyer_company_name: string;
  farmer_business_name: string;
  total_amount: number;
  currency: string;
  delivery_method: string;
  created_at: string;
}

export interface OrderItemRead {
  id: string;
  product_id: string | null;
  product_name_snapshot: string;
  unit_price: number;
  quantity: number;
  unit: string;
  total_price: number;
}

export interface OrderStatusHistoryRead {
  old_status: OrderStatus | null;
  new_status: OrderStatus;
  note: string | null;
  created_at: string;
}

export interface AddressRead {
  id: string;
  title: string | null;
  address_line: string;
  city: string | null;
  district: string | null;
  latitude: number | null;
  longitude: number | null;
}

export interface AdminOrderRead {
  id: string;
  order_group_id: string;
  order_number: string;
  status: OrderStatus;
  buyer_id: string;
  buyer_company_name: string;
  farmer_id: string;
  farmer_business_name: string;
  items: OrderItemRead[];
  subtotal: number;
  delivery_fee: number;
  platform_fee: number;
  total_amount: number;
  currency: string;
  delivery_method: string;
  pickup_address: AddressRead;
  delivery_address: AddressRead | null;
  buyer_note: string | null;
  farmer_note: string | null;
  cancellation_reason: string | null;
  status_history: OrderStatusHistoryRead[];
  payment_status: string | null;
  delivery_status: string | null;
  driver_id: string | null;
  created_at: string;
  confirmed_at: string | null;
  cancelled_at: string | null;
  completed_at: string | null;
}
