import type { ProductUnit } from "./product";

export interface CartProductSummary {
  id: string;
  name: string;
  slug: string;
  unit: ProductUnit;
  current_price: number;
  available_quantity: number;
  minimum_order_quantity: number;
  is_active: boolean;
  image_url: string | null;
}

export interface CartItem {
  id: string;
  cart_id: string;
  product_id: string;
  quantity: number;
  price_snapshot: number;
  subtotal: number;
  price_changed: boolean;
  product: CartProductSummary;
  created_at: string;
  updated_at: string;
}

export interface Cart {
  id: string;
  buyer_id: string;
  items: CartItem[];
  items_total: number;
  farmers_count: number;
  created_at: string;
  updated_at: string;
}

export interface CartValidationIssue {
  cart_item_id: string;
  product_id: string;
  code: string;
  message: string;
}

export interface CartValidationResult {
  is_valid: boolean;
  issues: CartValidationIssue[];
}
