export interface ReviewBuyerSummary {
  id: string;
  company_name: string;
}

export interface ProductReviewListItem {
  id: string;
  buyer: ReviewBuyerSummary;
  rating: number;
  comment: string | null;
  images: string[] | null;
  created_at: string;
}

export interface ProductReview {
  id: string;
  product_id: string;
  buyer_id: string;
  order_item_id: string;
  rating: number;
  comment: string | null;
  images: string[] | null;
  created_at: string;
  updated_at: string;
}

export interface StockAlert {
  id: string;
  product_id: string;
  created_at: string;
  notified_at: string | null;
}

export interface SearchHistoryEntry {
  id: string;
  query: string;
  created_at: string;
}

export interface ProductSuggestion {
  id: string;
  name: string;
  slug: string;
}
