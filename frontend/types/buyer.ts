export type BusinessType =
  | "RESTAURANT"
  | "SHOP"
  | "SUPERMARKET"
  | "CAFE"
  | "HOTEL"
  | "CANTEEN"
  | "OTHER";

export type BuyerStatus = "ACTIVE" | "SUSPENDED";

export interface BuyerProfile {
  id: string;
  user_id: string;
  company_name: string;
  business_type: BusinessType;
  tax_id: string | null;
  description: string | null;
  phone: string;
  full_name: string | null;
  rating: number;
  status: BuyerStatus;
  created_at: string;
  updated_at: string;
}

export interface BuyerDashboard {
  total_orders: number;
  pending_orders: number;
  completed_orders: number;
  cancelled_orders: number;
  total_spent: number;
  favorite_products: number;
  favorite_farmers: number;
  saved_addresses: number;
  rating: number;
  profile_completion_percentage: number;
}

export const BUSINESS_TYPE_LABELS: Record<BusinessType, string> = {
  RESTAURANT: "Restoran",
  SHOP: "Do'kon",
  SUPERMARKET: "Supermarket",
  CAFE: "Kafe",
  HOTEL: "Mehmonxona",
  CANTEEN: "Oshxona",
  OTHER: "Boshqa",
};

// -- Phase 15: buyer self-service analytics -------------------------------

export interface BuyerAnalytics {
  orders: number;
  completed_orders: number;
  cancelled_orders: number;
  total_spending: number;
  average_order_value: number;
  repeat_orders: number;
  favorite_categories: { category_id: string; revenue: number }[];
}
