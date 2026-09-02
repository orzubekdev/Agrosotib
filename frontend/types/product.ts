export type ProductUnit = "KG" | "TON" | "LITER" | "PIECE" | "BOX";
export type ProductStatus = "DRAFT" | "ACTIVE" | "OUT_OF_STOCK" | "INACTIVE";

export const UNIT_LABELS: Record<ProductUnit, string> = {
  KG: "kg",
  TON: "tonna",
  LITER: "litr",
  PIECE: "dona",
  BOX: "quti",
};

export const STATUS_LABELS: Record<ProductStatus, string> = {
  DRAFT: "Qoralama",
  ACTIVE: "Faol",
  OUT_OF_STOCK: "Tugagan",
  INACTIVE: "Nofaol",
};

export interface Category {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  is_active: boolean;
}

export interface FarmerSummary {
  id: string;
  business_name: string;
  rating: number;
  verification_status: "PENDING" | "APPROVED" | "REJECTED";
}

export interface FarmSummary {
  id: string;
  name: string;
  city: string | null;
  district: string | null;
}

export interface ProductImage {
  id: string;
  product_id: string;
  image_url: string;
  sort_order: number;
  created_at: string;
}

export interface ProductListItem {
  id: string;
  name: string;
  slug: string;
  price: number;
  currency: string;
  unit: ProductUnit;
  available_quantity: number;
  minimum_order_quantity: number;
  delivery_available: boolean;
  pickup_available: boolean;
  image_url: string | null;
  farmer: FarmerSummary;
  average_rating: number | null;
  review_count: number;
  distance_km: number | null;
  created_at: string;
}

export interface ProductDetail {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  price: number;
  currency: string;
  unit: ProductUnit;
  available_quantity: number;
  minimum_order_quantity: number;
  harvest_date: string | null;
  // Free-form specs (brand/RAM/storage, material/size/color, ...) — any
  // product category, not just agriculture. Absent/null means none were set.
  attributes: Record<string, string> | null;
  delivery_available: boolean;
  pickup_available: boolean;
  images: ProductImage[];
  category: Category;
  farmer: FarmerSummary;
  farm: FarmSummary | null;
  rating: number;
  average_rating: number | null;
  review_count: number;
  created_at: string;
}

// Re-exported for convenience so pages don't need to import from two files.
export type { Page } from "./favorite";

export interface FarmerProduct {
  id: string;
  farmer_id: string;
  farm_id: string | null;
  category_id: string;
  name: string;
  slug: string;
  description: string | null;
  price: number;
  currency: string;
  unit: ProductUnit;
  available_quantity: number;
  minimum_order_quantity: number;
  harvest_date: string | null;
  attributes: Record<string, string> | null;
  delivery_available: boolean;
  pickup_available: boolean;
  status: ProductStatus;
  view_count: number;
  images: ProductImage[];
  created_at: string;
  updated_at: string;
}
