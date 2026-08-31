import type { VerificationStatus } from "./common";

export type FarmerStatus = "ACTIVE" | "SUSPENDED";
export type DriverStatus = "OFFLINE" | "AVAILABLE" | "BUSY" | "ON_DELIVERY";
export type DriverAdminStatus = "ACTIVE" | "SUSPENDED";
export type BuyerStatus = "ACTIVE" | "SUSPENDED";

export const DRIVER_STATUS_LABELS: Record<DriverStatus, string> = {
  OFFLINE: "Oflayn",
  AVAILABLE: "Mavjud",
  BUSY: "Band",
  ON_DELIVERY: "Yetkazishda",
};

export interface AdminFarmerRead {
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
  farms_count: number;
  created_at: string;
  updated_at: string;
}

export interface DriverPerformanceRead {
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

export interface AdminDriverRead {
  id: string;
  user_id: string;
  full_name: string | null;
  phone: string;
  license_number: string | null;
  verification_status: VerificationStatus;
  status: DriverStatus;
  admin_status: DriverAdminStatus;
  rating: number;
  total_deliveries: number;
  acceptance_rate: number;
  vehicles_count: number;
  created_at: string;
  updated_at: string;
}

export interface AdminBuyerRead {
  id: string;
  user_id: string;
  company_name: string;
  business_type: string;
  tax_id: string | null;
  description: string | null;
  phone: string;
  full_name: string | null;
  rating: number;
  status: BuyerStatus;
  created_at: string;
  updated_at: string;
}

export interface FarmerDocumentRead {
  id: string;
  farmer_id: string;
  document_type: "ID" | "BUSINESS_DOCUMENT" | "FARM_CERTIFICATE" | "OTHER";
  document_number: string | null;
  file_url: string;
  status: "PENDING" | "APPROVED" | "REJECTED" | "EXPIRED";
  expires_at: string | null;
  created_at: string;
}
