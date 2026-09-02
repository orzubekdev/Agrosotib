export interface ProductCategory {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  is_active: boolean;
  parent_id: string | null;
  image_url: string | null;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export type ProductModerationStatus =
  | "PENDING"
  | "APPROVED"
  | "REJECTED"
  | "SUSPENDED";
export type ProductStatus = "DRAFT" | "ACTIVE" | "OUT_OF_STOCK" | "INACTIVE";
export type ProductRejectionReason =
  | "INVALID_INFORMATION"
  | "BAD_PHOTO"
  | "WRONG_CATEGORY"
  | "PROHIBITED_PRODUCT"
  | "DUPLICATE"
  | "OTHER";

export const MODERATION_STATUS_LABELS: Record<ProductModerationStatus, string> =
  {
    PENDING: "Kutilmoqda",
    APPROVED: "Tasdiqlangan",
    REJECTED: "Rad etilgan",
    SUSPENDED: "To'xtatilgan",
  };

export const REJECTION_REASON_LABELS: Record<ProductRejectionReason, string> = {
  INVALID_INFORMATION: "Noto'g'ri ma'lumot",
  BAD_PHOTO: "Sifatsiz rasm",
  WRONG_CATEGORY: "Noto'g'ri kategoriya",
  PROHIBITED_PRODUCT: "Taqiqlangan mahsulot",
  DUPLICATE: "Takroriy",
  OTHER: "Boshqa",
};

export interface AdminProductRead {
  id: string;
  name: string;
  slug: string;
  status: ProductStatus;
  moderation_status: ProductModerationStatus;
  rejection_reason: ProductRejectionReason | null;
  price: number;
  farmer_id: string;
  farmer_business_name: string;
  attributes: Record<string, string> | null;
  created_at: string;
}
