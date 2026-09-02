export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
}

// FARMER kept for backward compatibility only — every account was migrated to
// SELLER (Phase 23: farmer -> seller domain migration); the filter below uses
// SELLER since that's what /admin/users?role=... actually matches now.
export type UserRole = "FARMER" | "SELLER" | "BUYER" | "DRIVER" | "ADMIN";
export type UserAccountStatus = "ACTIVE" | "BLOCKED" | "SUSPENDED";
export type VerificationStatus = "PENDING" | "APPROVED" | "REJECTED";

export const USER_ACCOUNT_STATUS_LABELS: Record<UserAccountStatus, string> = {
  ACTIVE: "Faol",
  BLOCKED: "Bloklangan",
  SUSPENDED: "To'xtatilgan",
};

export const VERIFICATION_STATUS_LABELS: Record<VerificationStatus, string> = {
  PENDING: "Kutilmoqda",
  APPROVED: "Tasdiqlangan",
  REJECTED: "Rad etilgan",
};

export const ROLE_LABELS: Partial<Record<UserRole, string>> = {
  SELLER: "Sotuvchi",
  BUYER: "Xaridor",
  DRIVER: "Haydovchi",
  ADMIN: "Admin",
};
