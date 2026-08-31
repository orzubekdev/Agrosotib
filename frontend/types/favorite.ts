export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
}

export interface FavoriteFarmer {
  id: string;
  farmer_id: string;
  business_name: string;
  rating: number;
  verification_status: "PENDING" | "APPROVED" | "REJECTED";
  created_at: string;
}

export interface FavoriteProduct {
  id: string;
  product_id: string;
  name: string;
  price: number;
  unit: string;
  status: string;
  created_at: string;
}
