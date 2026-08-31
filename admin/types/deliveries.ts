export type DeliveryRequestStatus =
  | "SEARCHING"
  | "ASSIGNED"
  | "DRIVER_ARRIVED"
  | "PICKED_UP"
  | "IN_TRANSIT"
  | "DELIVERED"
  | "CANCELLED";

export const DELIVERY_STATUS_LABELS: Record<DeliveryRequestStatus, string> = {
  SEARCHING: "Qidirilmoqda",
  ASSIGNED: "Tayinlandi",
  DRIVER_ARRIVED: "Yetib keldi",
  PICKED_UP: "Yuk olindi",
  IN_TRANSIT: "Yo'lda",
  DELIVERED: "Yetkazildi",
  CANCELLED: "Bekor qilindi",
};

export interface AdminDeliveryRead {
  id: string;
  order_id: string;
  status: DeliveryRequestStatus;
  distance_km: number | null;
  total_price: number | null;
  cargo_weight_kg: number;
  created_at: string;
}

export interface CandidateDriver {
  driver_id: string;
  full_name: string | null;
  phone: string;
  rating: number;
  distance_km: number;
}
