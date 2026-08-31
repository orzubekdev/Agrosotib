export type VerificationStatus = "PENDING" | "APPROVED" | "REJECTED";
export type FarmerStatus = "ACTIVE" | "SUSPENDED";

export interface FarmerProfile {
  id: string;
  user_id: string;
  business_name: string;
  description: string | null;
  phone: string;
  full_name: string | null;
  rating: number;
  total_sales: number;
  verification_status: VerificationStatus;
  status: FarmerStatus;
  created_at: string;
  updated_at: string;
}

export interface Farm {
  id: string;
  farmer_id: string;
  name: string;
  description: string | null;
  address_id: string | null;
  area_hectare: number | null;
  latitude: number | null;
  longitude: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface FarmerDashboard {
  total_products: number;
  active_products: number;
  total_orders: number;
  pending_orders: number;
  completed_orders: number;
  total_sales: number;
  current_balance: number;
  rating: number;
  profile_completion_percentage: number;
}

// -- Phase 15: farmer self-service analytics ------------------------------

export interface FarmerAnalyticsOverview {
  orders: number | null;
  revenue: number | null;
  average_order_value: number | null;
  average_rating: number | null;
  top_farmers: { id: string; business_name: string; revenue: number }[];
}

export interface FarmerProductAnalyticsItem {
  product_id: string;
  name: string;
  views: number;
  orders: number;
  units_sold: number;
  revenue: number;
  cancellations: number;
}
