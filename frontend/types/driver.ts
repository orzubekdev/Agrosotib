import type { DeliveryMethod, OrderStatus } from "./order";

export type DriverStatus = "OFFLINE" | "AVAILABLE" | "BUSY" | "ON_DELIVERY";
export type VehicleType =
  | "CAR"
  | "MINIVAN"
  | "VAN"
  | "TRUCK"
  | "REFRIGERATED_TRUCK"
  | "OTHER";
export type VehicleDocumentType = "TECH_PASSPORT" | "INSURANCE" | "OTHER";
export type DocumentStatus = "PENDING" | "APPROVED" | "REJECTED" | "EXPIRED";
export type VerificationStatus = "PENDING" | "APPROVED" | "REJECTED";

export type DeliveryRequestStatus =
  | "SEARCHING"
  | "ASSIGNED"
  | "DRIVER_ARRIVED"
  | "PICKED_UP"
  | "IN_TRANSIT"
  | "DELIVERED"
  | "CANCELLED"
  | "FAILED";

export type DriverOfferStatus =
  | "SENT"
  | "ACCEPTED"
  | "REJECTED"
  | "EXPIRED"
  | "CANCELLED";

export type RejectionReason =
  | "LOW_PRICE"
  | "TOO_FAR"
  | "HEAVY_CARGO"
  | "WRONG_ROUTE"
  | "BUSY"
  | "OTHER";

export type DriverCancellationReason =
  | "VEHICLE_PROBLEM"
  | "EMERGENCY"
  | "WRONG_CARGO"
  | "CUSTOMER_UNAVAILABLE"
  | "OTHER";

export const DRIVER_STATUS_LABELS: Record<DriverStatus, string> = {
  OFFLINE: "Oflayn",
  AVAILABLE: "Onlayn",
  BUSY: "Band",
  ON_DELIVERY: "Yo'lda",
};

export const VEHICLE_TYPE_LABELS: Record<VehicleType, string> = {
  CAR: "Yengil avtomobil",
  MINIVAN: "Miniven",
  VAN: "Furgon",
  TRUCK: "Yuk mashinasi",
  REFRIGERATED_TRUCK: "Muzlatgichli yuk mashinasi",
  OTHER: "Boshqa",
};

export const VEHICLE_DOCUMENT_TYPE_LABELS: Record<VehicleDocumentType, string> =
  {
    TECH_PASSPORT: "Texpasport",
    INSURANCE: "Sug'urta",
    OTHER: "Boshqa",
  };

export const REJECTION_REASON_LABELS: Record<RejectionReason, string> = {
  LOW_PRICE: "Narx past",
  TOO_FAR: "Juda uzoq",
  HEAVY_CARGO: "Yuk og'ir",
  WRONG_ROUTE: "Yo'nalish mos emas",
  BUSY: "Band",
  OTHER: "Boshqa sabab",
};

export const DRIVER_CANCELLATION_REASON_LABELS: Record<
  DriverCancellationReason,
  string
> = {
  VEHICLE_PROBLEM: "Transport muammosi",
  EMERGENCY: "Favqulodda holat",
  WRONG_CARGO: "Yuk noto'g'ri",
  CUSTOMER_UNAVAILABLE: "Mijoz topilmadi",
  OTHER: "Boshqa sabab",
};

export const DELIVERY_STATUS_LABELS: Record<DeliveryRequestStatus, string> = {
  SEARCHING: "Haydovchi qidirilmoqda",
  ASSIGNED: "Tayinlandi",
  DRIVER_ARRIVED: "Yetib keldi",
  PICKED_UP: "Yuk olindi",
  IN_TRANSIT: "Yo'lda",
  DELIVERED: "Yetkazildi",
  CANCELLED: "Bekor qilindi",
  FAILED: "Haydovchi topilmadi",
};

export interface DriverProfile {
  id: string;
  user_id: string;
  full_name: string | null;
  phone: string;
  license_number: string | null;
  verification_status: VerificationStatus;
  status: DriverStatus;
  rating: number;
  total_deliveries: number;
  acceptance_rate: number;
  created_at: string;
  updated_at: string;
}

export interface DriverDashboard {
  status: DriverStatus;
  rating: number;
  total_deliveries: number;
  today_deliveries: number;
  today_earnings: number;
  pending_offers: number;
  current_delivery_id: string | null;
}

export interface DriverEarnings {
  today_earnings: number;
  weekly_earnings: number;
  monthly_earnings: number;
  total_earnings: number;
  completed_deliveries: number;
}

// -- Phase 15: driver self-service analytics ------------------------------

export interface DriverPerformance {
  date_from: string;
  date_to: string;
  completed_deliveries: number;
  acceptance_rate: number;
  cancellation_rate: number;
  average_rating: number;
  average_delivery_seconds: number | null;
  total_distance_km: number;
  total_earnings: number;
}

export interface DriverEarningsPeriod {
  today: number;
  week: number;
  month: number;
  year: number;
  all_time: number;
}

export interface Vehicle {
  id: string;
  driver_id: string;
  vehicle_type: VehicleType;
  brand: string | null;
  model: string | null;
  plate_number: string;
  capacity_kg: number;
  year: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface VehicleDocument {
  id: string;
  vehicle_id: string;
  document_type: VehicleDocumentType;
  document_number: string | null;
  file_url: string;
  status: DocumentStatus;
  expires_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PointRead {
  latitude: number;
  longitude: number;
}

export interface OrderSummaryForDriver {
  order_number: string;
  pickup_address_line: string;
  delivery_address_line: string | null;
  buyer_note: string | null;
}

export interface DriverOfferRead {
  id: string;
  delivery_request_id: string;
  status: DriverOfferStatus;
  offered_price: number;
  distance_to_pickup_km: number | null;
  // Phase 13 — driver's own cut, shown before accept (null only for offers
  // created before this phase, never recomputed retroactively).
  driver_earning: number | null;
  estimated_arrival_minutes: number | null;
  rejection_reason: RejectionReason | null;
  sent_at: string;
  responded_at: string | null;
}

export interface DriverOfferJobCard {
  offer: DriverOfferRead;
  order: OrderSummaryForDriver;
  pickup: PointRead;
  destination: PointRead;
  distance_km: number | null;
  cargo_weight_kg: number;
  vehicle_type_required: VehicleType | null;
  expires_at: string;
}

export interface DeliveryRequestRead {
  id: string;
  order_id: string;
  cargo_weight_kg: number;
  cargo_volume: number | null;
  vehicle_type_required: VehicleType | null;
  distance_km: number | null;
  base_price: number | null;
  distance_price: number | null;
  weight_price: number | null;
  vehicle_fee: number | null;
  urgency_fee: number | null;
  total_price: number | null;
  currency: string;
  status: DeliveryRequestStatus;
  created_at: string;
  updated_at: string;
}

export interface DriverDeliveryRead {
  assignment_id: string;
  delivery_request: DeliveryRequestRead;
  order: OrderSummaryForDriver;
  pickup: PointRead;
  destination: PointRead;
  order_status: OrderStatus;
  assigned_at: string;
  accepted_at: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface BuyerDriverLocationRead {
  driver_full_name: string | null;
  driver_rating: number;
  vehicle_type: VehicleType | null;
  vehicle_plate_number: string;
  latitude: number | null;
  longitude: number | null;
  updated_at: string | null;
  eta_minutes: number | null;
  delivery_status: DeliveryRequestStatus;
}

// re-exported for pages that only import from types/driver
export type { DeliveryMethod, OrderStatus };
